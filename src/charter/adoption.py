"""Bringing in a project that already has its own intent, spec and checks."""

from pathlib import PurePosixPath

from charter import documents as docs
from charter import workspace
from charter.bench import Bench

INTENT_WORDS = ("readme", "product", "prd", "requirements", "vision", "constitution", "rulings")
SPEC_WORDS = ("spec", "contract", "openapi", "swagger")
TEST_FOLDERS = {"test", "tests", "__tests__", "spec", "specs", "e2e", "acceptance"}
COMMAND_FILES = {
    "makefile", "justfile", "package.json", "pyproject.toml", "tox.ini", "cargo.toml", "go.mod",
    "rakefile", "gemfile", "package.swift", "build.gradle", "build.gradle.kts", "pom.xml",
    "mix.exs", "composer.json",
}
PROSE = {".md", ".markdown", ".rst", ".txt", ".adoc", ".hum"}


def classify(path: str) -> str | None:
    """Guess from the name alone. A person decides what each file is really for."""
    pure = PurePosixPath(path.lower())
    folders, stem = pure.parts[:-1], pure.name.split(".")[0]
    prose = pure.suffix in PROSE
    if ".humans" in folders or pure.suffix == ".hum":
        return "intent"
    if ".github" in folders and "workflows" in folders or pure.name in COMMAND_FILES:
        return "commands"
    if ".spec" in folders or pure.suffix == ".feature" or (
        (prose or pure.suffix in (".json", ".yaml", ".yml"))
        and (any(word in stem for word in SPEC_WORDS) or prose and {"spec", "specs"} & {*folders})
    ):
        return "spec"
    if prose and any(word in stem for word in INTENT_WORDS):
        return "intent"
    if TEST_FOLDERS & {*folders} or stem.startswith("test_") or stem.endswith(("_test", "_spec")) \
            or {"test", "spec"} & {*pure.name.split(".")[1:-1]}:
        return "checks"
    return None


def discover(location: str) -> dict:
    """List likely intent, spec and checks. Nothing from the project is run."""
    source = workspace.read_source(location, allow_unsupported=True)
    found = {name: [] for name in ("intent", "spec", "checks", "commands")}
    other = 0
    for path in source.tree:
        if group := classify(path):
            found[group].append(path)
        else:
            other += 1
    return {
        "charter": docs.INVENTORY,
        "commit": source.commit,
        "tree": workspace.tree_digest(source.tree),
        **found,
        "unsupported": source.unsupported,
        "other_files": other,
    }


def draft_spec(inventory: dict, name: str) -> dict:
    """A spec that asks about what was found, so existing files can be mapped, not rewritten."""

    def listed(group):
        return ", ".join(inventory[group]) or "none found"

    return {
        "charter": docs.SPEC,
        "id": name,
        "intent": "",
        "behaviors": [],
        "checks": [],
        "open_questions": [
            f"Which of these still says what the project is for? {listed('intent')}",
            f"Which of these still describes what it should do? {listed('spec')}",
            f"Which commands run these checks, and what would an outsider see when each passes? "
            f"Checks: {listed('checks')}. Commands may be defined in: {listed('commands')}",
        ],
    }


def adopt(spec: dict, location: str, run: list[str], bench: Bench):
    """Record which of a finished spec's checks hold today. This accepts no work."""
    docs.validate_spec(spec)
    docs.strings(run, "--run")
    if unknown := set(run) - {check["id"] for check in spec["checks"]}:
        raise docs.Invalid(f"--run names unknown checks: {', '.join(sorted(unknown))}")
    source = workspace.read_source(location)
    bench.require_inputs(spec, source.tree)
    skip = {check["id"]: "no permission to run"
            for check in spec["checks"] if check["id"] not in run}
    built, checks, outputs = bench.run(spec["checks"], source.tree, skip)
    statuses = {result["status"] for result in ([built] if built else []) + checks}
    if statuses == {"passed"}:
        verdict = "holds"
    else:
        verdict = "incomplete" if statuses <= {"passed", "skipped", "unavailable", "timed_out"} \
            else "does_not_hold"
    document = {
        "charter": docs.ADOPTION,
        "spec": spec,
        "commit": source.commit,
        "tree": workspace.tree_digest(source.tree),
        "verdict": verdict,
        "checks": checks,
        "isolation": bench.isolation.describe(),
        "oracle": bench.describe_oracle(),
        "build": bench.build,
        "build_result": built,
    }
    return document, outputs
