"""The order, check and gate steps."""

from charter import documents as docs
from charter import workspace
from charter.documents import Invalid, Refused
from charter.bench import Bench
from charter.ratchet import follow


def make_order(spec: dict, base_at, edit: list, run: list, release: str,
               bench: Bench, ratchet: tuple[dict, str] | None = None) -> dict:
    """Pin a finished spec to a base tree on which it demonstrably does not hold yet."""
    docs.validate_spec(spec)
    permissions = {"edit": edit, "run": run, "release": release}
    docs.validate_permissions(permissions, spec)
    source = workspace.read_source(base_at)
    base = source.tree
    bench.require_inputs(spec, base)
    if ratchet:
        follow(ratchet[0], spec, source, bench.describe_oracle())

    baseline = {}
    for result in bench.run(spec["checks"], base, {})[1]:
        if result["status"] not in ("passed", "failed"):
            raise Refused(
                f"baseline unknown: {result['id']} was {result['status']} ({result['detail']})"
            )
        baseline[result["id"]] = result["status"]
    if "failed" not in baseline.values():
        raise Refused("every check already passes on the base, so they cannot show any new work")
    return {
        "charter": docs.ORDER,
        "spec": spec,
        "permissions": permissions,
        "base": workspace.manifest(base),
        "base_commit": source.commit,
        "baseline": baseline,
        "oracle": bench.describe_oracle(),
        "build": bench.build,
        "ratchet": ratchet[1] if ratchet else "",
    }


def open_order(path, expected_digest: str) -> dict:
    order, actual = docs.load(path)
    if actual != expected_digest:
        raise Refused(f"order digest is {actual}, expected {expected_digest}")
    docs.validate_order(order)
    return order


def decide(claimed: str, changed: dict, violations: list, build: dict, checks: list) -> str:
    statuses = {result["status"] for result in ([build] if build else []) + checks}
    if violations or "failed" in statuses:
        return "rejected"
    if claimed == "no_change" and not changed:
        return "no_change"
    if statuses != {"passed"}:
        return "incomplete"
    return "accepted"


def check_work(order: dict, order_digest: str, base_at, candidate_at, claim: dict,
               claim_digest: str, skip: dict, bench: Bench):
    """Judge a candidate tree. Return the receipt and each check's output."""
    docs.validate_claim(claim)
    spec, permissions = order["spec"], order["permissions"]
    if unknown := skip.keys() - {check["id"] for check in spec["checks"]}:
        raise Invalid(f"cannot skip unknown checks: {', '.join(sorted(unknown))}")
    base_source = workspace.read_source(base_at)
    base = base_source.tree
    if workspace.manifest(base) != order["base"]:
        raise Refused("the base tree does not match the one pinned in the order")
    if base_source.commit != order["base_commit"]:
        raise Refused(f"the order pins base commit {order['base_commit'] or '(a directory)'}")
    if bench.describe_oracle() != order["oracle"]:
        raise Refused("the oracle does not match the one pinned in the order")
    candidate_source = workspace.read_source(candidate_at)
    candidate = candidate_source.tree
    changed = workspace.changes(base, candidate)

    violations = []
    judging = {path for check in spec["checks"] for path in check["files"]}
    for path, change in changed.items():
        if path in judging:
            violations.append(f"check file {change}: {path}")
        elif not docs.in_scope(path, permissions["edit"]):
            violations.append(f"outside edit scope: {path} ({change})")
    if claim["order"] != order_digest:
        violations.append("the claim is for a different order")
    if claim["result"] == "done" and not changed:
        violations.append("claimed done, but nothing changed")
    if claim["result"] == "no_change" and changed:
        violations.append("claimed no change, but files changed")
    if set(claim["changed_paths"]) != changed.keys():
        violations.append("the claimed paths differ from the paths that changed")

    names = [check["id"] for check in spec["checks"]]
    if violations:
        reasons = dict.fromkeys(names, "not run: violations found first")
    elif not changed:
        reasons = dict.fromkeys(names, "not run: nothing changed")
    else:
        reasons = {name: f"by request: {reason}" for name, reason in skip.items()}
    built, checks, outputs = bench.run(spec["checks"], candidate, reasons)

    receipt = {
        "charter": docs.RECEIPT,
        "order": order_digest,
        "verdict": decide(claim["result"], changed, violations, built, checks),
        "claim": claim_digest,
        "claimed": claim["result"],
        "base_commit": base_source.commit,
        "base_tree": workspace.tree_digest(base),
        "candidate_commit": candidate_source.commit,
        "candidate_tree": workspace.tree_digest(candidate),
        "changed": changed,
        "ignored": candidate_source.ignored,
        "violations": violations,
        "checks": checks,
        "isolation": bench.isolation.describe(),
        "oracle": order["oracle"],
        "build": built,
    }
    return receipt, outputs


def gate(action: str, order: dict, order_digest: str, receipt: dict, candidate_at,
         verifier: str | None) -> None:
    """Raise Refused unless the action is permitted so far. This never performs the action.

    `verifier` is who signed the receipt, or None if that was not established.
    """
    docs.validate_receipt(receipt)
    if receipt["order"] != order_digest:
        raise Refused("the receipt is for a different order")
    candidate = workspace.read_source(candidate_at)
    if (workspace.tree_digest(candidate.tree), candidate.commit) != (
        receipt["candidate_tree"], receipt["candidate_commit"]
    ):
        raise Refused("the receipt is for different work than the candidate given")
    expected = [check["id"] for check in order["spec"]["checks"]]
    if [check["id"] for check in receipt["checks"]] != expected:
        raise Refused("the receipt does not cover exactly the checks in the order")
    if receipt["oracle"] != order["oracle"] or bool(receipt["build"]) != bool(order["build"]):
        raise Refused("the receipt does not cover the oracle and build in the order")
    # Decide again rather than trusting the stated verdict.
    verdict = decide(
        receipt["claimed"], receipt["changed"], receipt["violations"], receipt["build"],
        receipt["checks"],
    )
    if verdict != "accepted" or receipt["verdict"] != "accepted":
        raise Refused(f"the work was not accepted (verdict: {receipt['verdict']})")
    if action == "review":
        return

    if order["permissions"]["release"] != "explicit":
        raise Refused("release is off in this order")
    if verifier is None:
        raise Refused("release needs a signed receipt and --signers")
    if receipt["isolation"]["mode"] != "sandbox":
        raise Refused("release needs a receipt from sandboxed checks")
    if not (receipt["base_commit"] and receipt["candidate_commit"]):
        raise Refused("release needs a receipt for exact commits")


def authorize(authorization: dict, receipt_digest: str, verifier: str, signer: str) -> None:
    """Raise Refused unless a second party authorized the release of exactly this receipt."""
    docs.validate_authorization(authorization)
    if authorization["action"] != "release":
        raise Refused(f"the authorization is for {authorization['action']!r}, not release")
    if authorization["receipt"] != receipt_digest:
        raise Refused("the authorization is for a different receipt")
    if signer != authorization["authorized_by"]:
        raise Refused(f"the authorization names {authorization['authorized_by']!r}, "
                      f"but {signer!r} signed it")
    if signer == verifier:
        raise Refused("the receipt and its authorization were signed by the same party")
