"""Work split into stages that depend on each other.

Evidence is a folder with one subfolder for each finished stage, named after it, that holds
order.json, receipt.json and receipt.json.sig. Whoever holds those files can check them here.
"""

from pathlib import Path
from typing import NamedTuple

from charter import documents as docs
from charter import signing, workspace
from charter.documents import Invalid, Refused
from charter.ratchet import weakened
from charter.verdict import require_accepted, require_isolated


class State(NamedTuple):
    name: str  # accepted, ready, blocked, undecided or refused
    reason: str = ""
    order: dict | None = None
    # What later stages pin: the digests of the order and receipt, and the accepted commit.
    evidence: dict | None = None
    isolation: str = ""


class Graph:
    def __init__(self, path, expected_digest: str, evidence, signers: str):
        document, actual = docs.load(path)
        if actual != expected_digest:
            raise Refused(f"graph digest is {actual}, expected {expected_digest}")
        docs.validate_graph(document)
        if not Path(evidence).is_dir():
            raise Invalid(f"{evidence} is not a folder")
        self.nodes = {node["id"]: node for node in document["nodes"]}
        self.states = {}
        for name in self._in_order():
            self.states[name] = self._judge(name, Path(evidence) / name, signers)

    def _in_order(self) -> list[str]:
        done = {}
        while waiting := [name for name in self.nodes if name not in done]:
            ready = [name for name in waiting if done.keys() >= set(self.nodes[name]["needs"])]
            if not ready:
                raise Invalid(f"these stages depend on each other: {', '.join(waiting)}")
            done |= dict.fromkeys(ready)
        return list(done)

    def _judge(self, name: str, folder: Path, signers: str) -> State:
        if folder.exists():
            try:
                return self._read_evidence(name, folder, signers)
            except (Refused, Invalid, docs.NeedsAnswer) as error:
                return State("refused", str(error))
        if not self.nodes[name]["spec"]:
            return State("undecided")
        try:
            self.require_needs(name)
        except Refused as error:
            return State("blocked", str(error))
        return State("ready")

    def _read_evidence(self, name: str, folder: Path, signers: str) -> State:
        order, order_digest = docs.load(folder / "order.json")
        receipt, receipt_digest = docs.load(folder / "receipt.json")
        signing.signer(folder / "receipt.json", docs.RECEIPT, signers)
        docs.validate_order(order)
        docs.validate_receipt(receipt)
        if receipt["order"] != order_digest:
            raise Refused("the receipt is for a different order")
        self.require_stage(name, order)
        require_accepted(order, receipt)
        require_isolated(receipt)
        return State("accepted", "", order, {
            "order": order_digest, "receipt": receipt_digest,
            "commit": receipt["candidate_commit"]}, receipt["isolation"]["mode"])

    def _node(self, name: str) -> dict:
        if name not in self.nodes:
            raise Invalid(f"the graph has no stage {name!r}")
        return self.nodes[name]

    def require_needs(self, name: str) -> None:
        problems = []
        for need in self._node(name)["needs"]:
            state = self.states[need]
            if state.name == "refused":
                problems.append(f"{need}: {state.reason}")
            elif state.name != "accepted":
                problems.append(f"it needs {need}")
        if problems:
            raise Refused(f"{name} is blocked: {'; '.join(problems)}")

    def require_sandboxed(self, name: str) -> None:
        """Raise Refused unless every stage underneath was checked in the way a release needs."""
        for need in self.nodes[name]["needs"]:
            if self.states[need].isolation != "sandbox":
                raise Refused(f"{need} was not checked in the sandbox, which release needs")
            self.require_sandboxed(need)

    def describe(self, name: str) -> dict:
        """What an order for this stage pins."""
        return {"node": name,
                "needs": {need: self.states[need].evidence for need in self.nodes[name]["needs"]}}

    def _require_plan(self, name: str, spec: dict, edit: list) -> None:
        node = self._node(name)
        if not node["spec"]:
            raise Refused(f"{name} has no spec yet")
        if (actual := docs.digest(docs.encode(spec))) != node["spec"]:
            raise Refused(f"the spec is not the one the graph gives {name}: it is {actual}")
        if sorted(edit) != sorted(node["edit"]):
            raise Refused(f"the edit scope is not the one the graph gives {name}")

    def require_stage(self, name: str, order: dict) -> None:
        """Raise Refused unless an order is for this stage and what it depends on now."""
        stage = order.get("graph")
        if not stage:
            raise Refused("the order is not for a stage of a graph")
        if stage["node"] != name:
            raise Refused(f"the order is for stage {stage['node']}")
        self._require_plan(name, order["spec"], order["permissions"]["edit"])
        self.require_needs(name)
        needs = self.describe(name)["needs"]
        for need in sorted(needs.keys() | stage["needs"].keys()):
            if stage["needs"].get(need) != needs.get(need):
                raise Refused(f"{need} is not the work this order was built on")
        self.require_kept(name, order)

    def open(self, name: str, spec: dict, edit: list, base_at) -> None:
        """Raise Refused unless an order for this stage may start from this base."""
        self._require_plan(name, spec, edit)
        self.require_needs(name)
        for need in self.nodes[name]["needs"]:
            if not workspace.continues(base_at, self.states[need].evidence["commit"]):
                raise Refused(f"the base does not contain the accepted work of {need}")

    def require_kept(self, name: str, order: dict) -> None:
        """Raise Refused unless all that earlier stages promised still held where this one began."""
        for need in self.nodes[name]["needs"]:
            before = self.states[need].order
            lost = weakened(before["spec"], order["spec"])
            lost.pop("intent", None)
            if lost:
                raise Refused(f"{need}: " + ", ".join(f"{k} {v}" for k, v in lost.items()))
            for check in before["spec"]["checks"]:
                for path in check["files"]:
                    if order["base"].get(path) != before["base"][path]:
                        raise Refused(f"{need}: check file changed: {path}")
                if docs.uses(check, docs.ORACLE) and order["oracle"] != before["oracle"]:
                    raise Refused(f"{need}: its checks used a different oracle")
                if docs.uses(check, docs.BUILD_OUTPUT) and order["build"] != before["build"]:
                    raise Refused(f"{need}: its checks used a different build")
                if order["baseline"].get(check["id"]) != "passed":
                    raise Refused(f"{need}: {check['id']} no longer holds on this base")
