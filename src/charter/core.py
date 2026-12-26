"""The order, check and gate steps."""

from charter import documents as docs
from charter import workspace
from charter.documents import Invalid, Refused


def make_order(spec: dict, base_dir, edit: list, run: list, release: str) -> dict:
    """Pin a finished spec to a base tree on which it demonstrably does not hold yet."""
    docs.validate_spec(spec)
    permissions = {"edit": edit, "run": run, "release": release}
    docs.validate_permissions(permissions, spec)
    base, _ = workspace.read_tree(base_dir)
    for check in spec["checks"]:
        for path in check["files"]:
            if path not in base:
                raise Invalid(f"check {check['id']} lists {path}, which is not in the base")

    baseline = {}
    for check in spec["checks"]:
        result, _ = workspace.run_check(check, base)
        if result["status"] not in ("passed", "failed"):
            raise Refused(
                f"baseline unknown: {check['id']} was {result['status']} ({result['detail']})"
            )
        baseline[check["id"]] = result["status"]
    if "failed" not in baseline.values():
        raise Refused("every check already passes on the base, so they cannot show any new work")
    return {
        "charter": docs.ORDER,
        "spec": spec,
        "permissions": permissions,
        "base": workspace.manifest(base),
        "baseline": baseline,
    }


def open_order(path, expected_digest: str) -> dict:
    order, actual = docs.load(path)
    if actual != expected_digest:
        raise Refused(f"order digest is {actual}, expected {expected_digest}")
    docs.validate_order(order)
    return order


def decide(claimed: str, changed: dict, violations: list, checks: list) -> str:
    statuses = {check["status"] for check in checks}
    if violations or "failed" in statuses:
        return "rejected"
    if claimed == "no_change" and not changed:
        return "no_change"
    if statuses != {"passed"}:
        return "incomplete"
    return "accepted"


def check_work(order: dict, order_digest: str, base_dir, candidate_dir, claim: dict, skip: dict):
    """Judge a candidate tree. Return the receipt and each check's output."""
    docs.validate_claim(claim)
    spec, permissions = order["spec"], order["permissions"]
    if unknown := skip.keys() - {check["id"] for check in spec["checks"]}:
        raise Invalid(f"cannot skip unknown checks: {', '.join(sorted(unknown))}")
    base, _ = workspace.read_tree(base_dir)
    if workspace.manifest(base) != order["base"]:
        raise Refused("the base tree does not match the one pinned in the order")
    candidate, ignored = workspace.read_tree(candidate_dir)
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

    checks, outputs = [], {}
    for check in spec["checks"]:
        name = check["id"]
        if violations:
            result = {"id": name, "status": "skipped", "detail": "not run: violations found first"}
        elif not changed:
            result = {"id": name, "status": "skipped", "detail": "not run: nothing changed"}
        elif name in skip:
            result = {"id": name, "status": "skipped", "detail": f"by request: {skip[name]}"}
        else:
            result, outputs[name] = workspace.run_check(check, candidate)
        checks.append(result)

    receipt = {
        "charter": docs.RECEIPT,
        "order": order_digest,
        "verdict": decide(claim["result"], changed, violations, checks),
        "claimed": claim["result"],
        "base_tree": workspace.tree_digest(base),
        "candidate_tree": workspace.tree_digest(candidate),
        "changed": changed,
        "ignored": ignored,
        "violations": violations,
        "checks": checks,
        "isolation": workspace.ISOLATION,
    }
    return receipt, outputs


def gate(action: str, order: dict, order_digest: str, receipt: dict, receipt_digest: str,
         authorization: dict | None) -> None:
    """Raise Refused unless the action is permitted. This never performs the action."""
    docs.validate_receipt(receipt)
    if receipt["order"] != order_digest:
        raise Refused("the receipt is for a different order")
    expected = [check["id"] for check in order["spec"]["checks"]]
    if [check["id"] for check in receipt["checks"]] != expected:
        raise Refused("the receipt does not cover exactly the checks in the order")
    # Decide again rather than trusting the stated verdict.
    verdict = decide(
        receipt["claimed"], receipt["changed"], receipt["violations"], receipt["checks"]
    )
    if verdict != "accepted" or receipt["verdict"] != "accepted":
        raise Refused(f"the work was not accepted (verdict: {receipt['verdict']})")
    if action == "review":
        return

    if order["permissions"]["release"] != "explicit":
        raise Refused("release is off in this order")
    if authorization is None:
        raise Refused("release needs a separate authorization for this receipt")
    docs.validate_authorization(authorization)
    if authorization["action"] != "release":
        raise Refused(f"the authorization is for {authorization['action']!r}, not release")
    if authorization["receipt"] != receipt_digest:
        raise Refused("the authorization is for a different receipt")
