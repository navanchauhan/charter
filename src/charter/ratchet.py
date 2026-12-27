"""Raising what is guaranteed, as a stage of its own, before any work to meet it."""

from charter import documents as docs
from charter import workspace
from charter.documents import Invalid, Refused


def _weakened(old: dict, new: dict) -> dict[str, str]:
    """What the new spec takes away from the old one, by name."""
    found = {}
    if old["intent"] != new["intent"]:
        found["intent"] = "changed"
    for group, name in (("behaviors", "behavior"), ("checks", "check")):
        after = {item["id"]: item for item in new[group]}
        for item in old[group]:
            key = f"{name}:{item['id']}"
            if item["id"] not in after:
                found[key] = "removed"
                continue
            other = after[item["id"]]
            # Listing more files protects more, so only the loss of one counts.
            same = {k: v for k, v in item.items() if k != "files"} == {
                k: v for k, v in other.items() if k != "files"}
            if not same or set(item.get("files", ())) - set(other.get("files", ())):
                found[key] = "changed"
    return found


def compare(old: dict, new: dict, trees: tuple, oracles: tuple | None, scope: list[str],
            exceptions: dict[str, str]) -> dict:
    """Return a record of the stage. Refuse one that does work or silently takes a check away."""
    for spec in (old, new):
        docs.validate_spec(spec)
    docs.validate_scope(scope, "--scope")
    before, after = map(workspace.read_source, trees)
    changed = workspace.changes(before.tree, after.tree)
    if out := [path for path in changed if not docs.in_scope(path, scope)]:
        raise Refused(f"this stage may only change the spec and checks, not: {', '.join(out)}")

    weakened = _weakened(old, new)
    judging = {path for check in old["checks"] for path in check["files"]}
    weakened |= {f"file:{path}": how for path, how in changed.items() if path in judging}
    if any(docs.uses(check, docs.ORACLE) for check in old["checks"]):
        if not oracles:
            raise Invalid("the old spec uses an oracle: give --from-oracle and --to-oracle")
        first, second = map(workspace.read_source, oracles)
        weakened |= {f"oracle:{path}": how
                     for path, how in workspace.changes(first.tree, second.tree).items()
                     if how != "added"}
    if unexplained := sorted(weakened.keys() - exceptions.keys()):
        raise Refused("existing guarantees were touched; a person must allow each with "
                      "--exception NAME=REASON: "
                      + ", ".join(f"{name} ({weakened[name]})" for name in unexplained))
    if unused := sorted(exceptions.keys() - weakened.keys()):
        raise Invalid(f"exceptions that match nothing: {', '.join(unused)}")
    added = sorted({b["id"] for b in new["behaviors"]} - {b["id"] for b in old["behaviors"]})
    if not added and not exceptions:
        raise Refused("this stage adds no behavior")
    return {
        "charter": docs.RATCHET,
        "from_commit": before.commit, "from_tree": workspace.tree_digest(before.tree),
        "to_commit": after.commit, "to_tree": workspace.tree_digest(after.tree),
        "to_oracle_tree": workspace.tree_digest(second.tree) if oracles else "",
        "new_spec": docs.digest(docs.encode(new)),
        "scope": scope, "changed": changed, "added": added,
        "exceptions": {name: {"what": weakened[name], "reason": reason}
                       for name, reason in exceptions.items()},
    }


def follow(record: dict, spec: dict, base: workspace.Source, oracle: dict) -> None:
    """Raise Refused unless an order starts exactly where the ratchet stage ended."""
    docs.validate_ratchet(record)
    if (record["to_commit"], record["to_tree"]) != (
        base.commit, workspace.tree_digest(base.tree)
    ):
        raise Refused("the order does not start where the ratchet stage ended")
    if record["new_spec"] != docs.digest(docs.encode(spec)):
        raise Refused("the order's spec is not the one the ratchet stage ended with")
    if record["to_oracle_tree"] and record["to_oracle_tree"] != oracle.get("tree"):
        raise Refused("the order's oracle is not the one the ratchet stage ended with")
