"""One way to build and check a tree, shared by orders, receipts and adoption records."""

from charter import workspace
from charter.documents import ORACLE, BUILD_OUTPUT, Invalid, uses
from charter.isolation import Isolation


class Bench:
    """The isolation, the oracle and the build step that checks are run with."""

    def __init__(self, isolation: Isolation, oracle: str | None = None, build: dict | None = None):
        self.isolation = isolation
        self.oracle = workspace.read_source(oracle) if oracle else None
        self.build = build or {}

    def describe_oracle(self) -> dict:
        if not self.oracle:
            return {}
        return {"commit": self.oracle.commit, "tree": workspace.tree_digest(self.oracle.tree)}

    def require_inputs(self, spec: dict, tree: workspace.Tree) -> None:
        for check in spec["checks"]:
            if uses(check, ORACLE) and not self.oracle:
                raise Invalid(f"check {check['id']} needs --oracle")
            if uses(check, BUILD_OUTPUT) and not self.build:
                raise Invalid(f"check {check['id']} needs a build")
            for path in check["files"]:
                if path not in tree:
                    raise Invalid(f"check {check['id']} lists {path}, which is not in the tree")

    def run(self, checks: list, tree: workspace.Tree, skip: dict[str, str]):
        """Return the build's result, one result per check, and what they printed."""
        mounts = {ORACLE: self.oracle.tree} if self.oracle else {}
        built, results, outputs = {}, [], {}
        if self.build and any(check["id"] not in skip for check in checks):
            built, outputs["build"], artifact = workspace.run_build(
                self.build, tree, self.isolation)
            mounts[BUILD_OUTPUT] = artifact
        for check in checks:
            name = check["id"]
            if name in skip:
                result = {"id": name, "status": "skipped", "detail": skip[name]}
            elif built and built["status"] != "passed":
                result = {"id": name, "status": "unavailable",
                          "detail": f"the build gave no program ({built['status']})"}
            else:
                result, outputs[name] = workspace.run_check(check, tree, self.isolation, mounts)
            results.append(result)
        return built, results, outputs
