"""What a receipt's own contents add up to."""

from charter.documents import Refused


def decide(claimed: str, changed: dict, violations: list, build: dict, checks: list) -> str:
    statuses = {result["status"] for result in ([build] if build else []) + checks}
    if violations or "failed" in statuses:
        return "rejected"
    if claimed == "no_change" and not changed:
        return "no_change"
    if statuses != {"passed"}:
        return "incomplete"
    return "accepted"


def require_isolated(receipt: dict) -> None:
    """Raise Refused if the work ran where it could have read the key that signed its receipt."""
    if receipt["isolation"]["mode"] not in ("sandbox", "vm"):
        raise Refused("a signed receipt must come from sandboxed checks or a virtual machine; "
                      "one from local mode is a rehearsal, whoever signed it")


def require_accepted(order: dict, receipt: dict) -> None:
    """Raise Refused unless the receipt covers the whole order and shows that it was met."""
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
