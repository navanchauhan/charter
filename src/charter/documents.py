"""Shapes of the JSON documents. Unknown or missing fields are errors, never defaults."""

import hashlib
import json
from pathlib import Path, PurePosixPath

SPEC = "charter/spec/v0"
ORDER = "charter/order/v0"
CLAIM = "charter/claim/v0"
RECEIPT = "charter/receipt/v0"
AUTHORIZATION = "charter/authorization/v0"


class Invalid(Exception):
    """A document or argument is malformed."""


class Refused(Exception):
    """The request is well formed, but a pin or permission does not hold."""


class NeedsAnswer(Exception):
    """Only a person can supply what is missing."""

    def __init__(self, questions):
        super().__init__("\n".join(questions))
        self.questions = questions


def digest(data: bytes) -> str:
    return "sha256:" + hashlib.sha256(data).hexdigest()


def encode(document: dict) -> bytes:
    return (json.dumps(document, indent=2, sort_keys=True) + "\n").encode()


def load(path) -> tuple[dict, str]:
    """Return a JSON object and the digest of the exact bytes it was read from."""
    try:
        data = Path(path).read_bytes()
        document = json.loads(data, object_pairs_hook=_unique)
    except (OSError, ValueError) as error:
        raise Invalid(f"cannot read {path}: {error}") from error
    if not isinstance(document, dict):
        raise Invalid(f"{path} must contain a JSON object")
    return document, digest(data)


def _unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate key in JSON object")
    return result


def fields(value, where: str, shape: dict) -> None:
    if not isinstance(value, dict):
        raise Invalid(f"{where} must be an object")
    if missing := shape.keys() - value.keys():
        raise Invalid(f"{where} is missing: {', '.join(sorted(missing))}")
    if unknown := value.keys() - shape.keys():
        raise Invalid(f"{where} has unknown fields: {', '.join(sorted(unknown))}")
    for name, kind in shape.items():
        # type() rather than isinstance(), because True is an int in Python.
        if type(value[name]) is not kind:
            raise Invalid(f"{where}.{name} must be of type {kind.__name__}")


def strings(value: list, where: str) -> None:
    if not all(isinstance(item, str) and item for item in value):
        raise Invalid(f"{where} must contain only non-empty strings")
    if len(set(value)) != len(value):
        raise Invalid(f"{where} contains a duplicate")


def kind(document: dict, expected: str) -> None:
    if document.get("charter") != expected:
        raise Invalid(f'expected "charter": "{expected}", got {document.get("charter")!r}')


def relative(path: str, where: str) -> None:
    pure = PurePosixPath(path)
    if pure.is_absolute() or ".." in pure.parts or str(pure) != path or path == ".":
        raise Invalid(f"{where}: {path!r} is not a plain relative path")


def in_scope(path: str, scope: list[str]) -> bool:
    """A scope entry is an exact path, or `dir/**` for everything below dir."""
    return any(
        path.startswith(entry[:-2]) if entry.endswith("/**") else path == entry
        for entry in scope
    )


def validate_spec(spec: dict) -> None:
    """Raise Invalid for a malformed spec, NeedsAnswer for an unfinished one."""
    fields(spec, "spec", {
        "charter": str, "id": str, "intent": str,
        "behaviors": list, "checks": list, "open_questions": list,
    })
    kind(spec, SPEC)
    if not spec["id"]:
        raise Invalid("spec.id is empty")
    strings(spec["open_questions"], "spec.open_questions")

    for index, check in enumerate(spec["checks"]):
        where = f"spec.checks[{index}]"
        fields(check, where, {"id": str, "argv": list, "files": list, "timeout_s": int})
        if not check["argv"] or not all(isinstance(a, str) for a in check["argv"]):
            raise Invalid(f"{where}.argv must be a non-empty list of strings")
        if not check["files"]:
            raise Invalid(f"{where}.files must list the files that do the judging")
        strings(check["files"], f"{where}.files")
        for path in check["files"]:
            relative(path, f"{where}.files")
        if check["timeout_s"] < 1:
            raise Invalid(f"{where}.timeout_s must be at least 1")
    check_ids = [check["id"] for check in spec["checks"]]
    strings(check_ids, "check ids")

    questions = []
    if not spec["intent"].strip():
        questions.append(
            f"What should be true, and for whom, once {spec['id']!r} is done?"
        )
    if not spec["behaviors"]:
        questions.append(
            f"What is one thing a person outside the code could observe when {spec['id']!r} works?"
        )
    for index, behavior in enumerate(spec["behaviors"]):
        where = f"spec.behaviors[{index}]"
        fields(behavior, where, {"id": str, "observable": str, "check": str})
        if not behavior["observable"].strip():
            questions.append(
                f"What would a person outside the code observe when {behavior['id']!r} works?"
            )
        if not behavior["check"]:
            questions.append(f"Which check fails today and would pass once {behavior['id']!r} works?")
        elif behavior["check"] not in check_ids:
            raise Invalid(f"{where}.check names an unknown check: {behavior['check']}")
    strings([behavior["id"] for behavior in spec["behaviors"]], "behavior ids")
    questions.extend(spec["open_questions"])
    if questions:
        raise NeedsAnswer(questions)
    if unused := set(check_ids) - {b["check"] for b in spec["behaviors"]}:
        raise Invalid(f"checks not tied to any behavior: {', '.join(sorted(unused))}")


def validate_permissions(permissions: dict, spec: dict) -> None:
    fields(permissions, "permissions", {"edit": list, "run": list, "release": str})
    if not permissions["edit"]:
        raise Invalid("permissions.edit is empty: name at least one path the work may change")
    for name in ("edit", "run"):
        strings(permissions[name], f"permissions.{name}")
    for entry in permissions["edit"]:
        plain = entry.removesuffix("/**")
        relative(plain, "permissions.edit")
        if "*" in plain:
            raise Invalid(f"permissions.edit: {entry!r} must be an exact path or end in /**")
    if permissions["release"] not in ("off", "explicit"):
        raise Invalid('permissions.release must be "off" or "explicit"')

    known = {check["id"] for check in spec["checks"]}
    if unknown := set(permissions["run"]) - known:
        raise Invalid(f"permissions.run names unknown checks: {', '.join(sorted(unknown))}")
    if ungranted := known - set(permissions["run"]):
        raise Refused(f"no permission to run: {', '.join(sorted(ungranted))}")
    for check in spec["checks"]:
        for path in check["files"]:
            if in_scope(path, permissions["edit"]):
                raise Refused(f"the edit scope includes {path}, which judges the work")


def validate_order(order: dict) -> None:
    fields(order, "order", {
        "charter": str, "spec": dict, "permissions": dict, "base": dict, "baseline": dict,
    })
    kind(order, ORDER)
    validate_spec(order["spec"])
    validate_permissions(order["permissions"], order["spec"])


def validate_claim(claim: dict) -> None:
    fields(claim, "claim", {"charter": str, "order": str, "result": str, "changed_paths": list})
    kind(claim, CLAIM)
    strings(claim["changed_paths"], "claim.changed_paths")
    if claim["result"] not in ("done", "no_change"):
        raise Invalid('claim.result must be "done" or "no_change"')


def validate_receipt(receipt: dict) -> None:
    fields(receipt, "receipt", {
        "charter": str, "order": str, "verdict": str, "claimed": str,
        "base_tree": str, "candidate_tree": str, "changed": dict, "ignored": list,
        "violations": list, "checks": list, "isolation": str,
    })
    kind(receipt, RECEIPT)
    for index, check in enumerate(receipt["checks"]):
        fields(check, f"receipt.checks[{index}]", {"id": str, "status": str, "detail": str})


def validate_authorization(authorization: dict) -> None:
    fields(authorization, "authorization", {
        "charter": str, "action": str, "receipt": str, "authorized_by": str,
    })
    kind(authorization, AUTHORIZATION)
    if not authorization["authorized_by"].strip():
        raise Invalid("authorization.authorized_by is empty")
