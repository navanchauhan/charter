"""Packaging a project so it can be rebuilt without its source, then judged from outside."""

from charter import contracts, workspace
from charter import documents as docs
from charter.documents import Invalid, Refused

# Whoever rebuilds the project supplies this executable. Any language can.
PROGRAM_FOLDER = "program"
PROGRAM = f"{PROGRAM_FOLDER}/run"
PACKAGE_FILE = "reconstruction.json"

COPIED_LINES = 3
COPIED_CHARACTERS = 40


def _lines(data: bytes) -> list[str]:
    return [line.strip() for line in data.decode(errors="replace").splitlines() if line.strip()]


def _passages(data: bytes) -> dict[tuple[str, ...], int]:
    """Runs of consecutive non-blank lines long enough that a match is unlikely to be chance."""
    lines = [(number, line.strip()) for number, line in
             enumerate(data.decode(errors="replace").splitlines(), 1) if line.strip()]
    result = {}
    for start in range(len(lines) - COPIED_LINES + 1):
        window = lines[start:start + COPIED_LINES]
        text = tuple(line for _, line in window)
        if sum(map(len, text)) >= COPIED_CHARACTERS:
            result.setdefault(text, window[0][0])
    return result


def _find_copies(reference: workspace.Tree, exported: workspace.Tree,
                 shared: list[bytes]) -> list[str]:
    whole = {data: path for path, (_, data) in reference.items() if data.strip()}
    passages = {}
    for path, (_, data) in reference.items():
        for text in _passages(data):
            passages.setdefault(text, path)
    excused = {text for contract in shared for text in _passages(contract)}
    # A whole file is excused only if it has nothing but a contract in it.
    plain = [_lines(contract) for contract in shared]
    found = []
    for path, (_, data) in exported.items():
        if data in whole and _lines(data) not in plain:
            found.append(f"{path} is a copy of {whole[data]}")
            continue
        for text, line in _passages(data).items():
            if text in passages and text not in excused:
                found.append(f"{path}:{line} repeats part of {passages[text]}")
                break
    return found


def export(plan: dict, spec: dict, location: str):
    """Return the tree for the rebuilder, the tree for the judge, and files a person must view."""
    docs.validate_spec(spec)
    docs.validate_reconstruction(plan)
    tree = workspace.read_source(location).tree

    def select(name):
        for entry in plan[name]:
            if not any(docs.in_scope(path, [entry]) for path in tree):
                raise Invalid(f"reconstruction.{name}: nothing matches {entry}")
        return {path: item for path, item in tree.items() if docs.in_scope(path, plan[name])}

    given, withheld, reference = map(select, ("given", "withheld", "reference"))
    for first, second, label in ((given, withheld, "given and withheld"),
                                 (given, reference, "given and reference"),
                                 (withheld, reference, "withheld and reference")):
        if both := sorted(first.keys() & second.keys()):
            raise Refused(f"listed as both {label}: {', '.join(both)}")
    judge = given | withheld
    for path in judge:
        if path == PACKAGE_FILE or path.split("/")[0] == PROGRAM_FOLDER:
            raise Invalid(f"{path} is reserved for the package or the rebuilt program")
    for item in plan["visual_evidence"]:
        if item["file"] not in given:
            raise Refused(f"visual evidence is not given to the rebuilder: {item['file']}")
    for check in spec["checks"]:
        for path in check["files"]:
            if path not in judge:
                raise Refused(f"check {check['id']} needs {path}, which is not exported")
        if not docs.uses(check, docs.ORACLE) and not any(p in withheld for p in check["files"]):
            raise Refused(f"check {check['id']} is not withheld from the rebuilder")
    declared = plan.get("shared_contracts", [])
    if copies := _find_copies(reference, judge, contracts.read(declared, given)):
        raise Refused("reference source found in the export: " + "; ".join(copies))

    contract = {
        "charter": docs.PACKAGE,
        "id": plan["id"],
        "intent": spec["intent"],
        # Without the checks, whose commands could give expected results away.
        "behaviors": [{"id": b["id"], "observable": b["observable"]} for b in spec["behaviors"]],
        "program": PROGRAM,
        "files": workspace.manifest(given),
        **{name: plan[name] for name in ("interface", "visual_evidence", *docs.PRESERVED)},
        **({"shared_contracts": declared} if declared else {}),
    }
    package = given | {PACKAGE_FILE: ("100644", docs.encode(contract))}
    opaque = []
    for path, (_, data) in sorted(judge.items()):
        try:
            data.decode()
        except UnicodeDecodeError:
            opaque.append(path)
    return package, judge, opaque
