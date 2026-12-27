"""Command line. Results go to stdout, explanations to stderr."""

import argparse
import sys
from pathlib import Path

from charter import adoption, core, portable, ratchet, reconstruction, signing, workspace
from charter import documents as docs
from charter.bench import Bench
from charter.graph import Graph
from charter.isolation import Isolation

OK, REJECTED, INVALID, NEEDS_ANSWER, INCOMPLETE, NO_CHANGE = range(6)
VERDICT_EXIT = {
    "accepted": OK, "rejected": REJECTED, "incomplete": INCOMPLETE, "no_change": NO_CHANGE,
    "holds": OK, "does_not_hold": REJECTED,
}


def say(message: str) -> None:
    print(message, file=sys.stderr)


def outside(path, *trees: str) -> Path:
    """Refuse a path inside a directory that is being judged."""
    target = Path(path).resolve()
    for tree in trees:
        if target.is_relative_to(Path(tree).resolve()):
            raise docs.Invalid(f"{path} is inside {tree}; keep documents and keys outside the work")
    return target


def writable(path: str, *trees: str) -> Path:
    """Refuse to overwrite a document or to write into a tree that is being judged."""
    target = outside(path, *trees)
    for taken in (target, Path(f"{target}.sig")):
        if taken.exists():
            raise docs.Invalid(f"{taken} already exists")
    if not target.parent.is_dir():
        raise docs.Invalid(f"{target.parent} is not a directory")
    return target


def write(target: Path, document: dict, key: str | None = None) -> str:
    data = docs.encode(document)
    # Sign first, so a problem with the key leaves nothing behind.
    signature = signing.sign(data, key, document["charter"]) if key else None
    with target.open("xb") as file:
        file.write(data)
    if signature:
        with Path(f"{target}.sig").open("xb") as file:
            file.write(signature)
    return docs.digest(data)


def make_bench(args, build: dict | None, *protected) -> Bench:
    isolation = Isolation(args.isolation, args.allow_read, list(protected), args.guest)
    return Bench(isolation, args.oracle, build)


def require_private_key(args, *trees) -> None:
    """Refuse a signing key that the work being judged could read. Nothing has run yet."""
    if not args.key:
        return
    if args.isolation == "local":
        raise docs.Refused(
            "--key needs --isolation sandbox or vm: in local mode the work being judged could read "
            "the key. Leave out --key for an unsigned rehearsal")
    outside(args.key, *trees, *filter(None, [args.oracle]))


def load_build(args) -> dict | None:
    if not args.build:
        return None
    build, _ = docs.load(args.build)
    docs.validate_build(build)
    return build


def reasons(entries: list[str], option: str) -> dict[str, str]:
    result = {}
    for entry in entries:
        name, _, reason = entry.partition("=")
        if not reason.strip():
            raise docs.Invalid(f"{option} needs NAME=REASON")
        result[name] = reason
    return result


def load_graph(args) -> Graph | None:
    parts = (args.graph, args.graph_digest, args.evidence)
    if not any(parts):
        return None
    if not all(parts) or not args.signers:
        raise docs.Invalid("a graph needs --graph, --graph-digest, --evidence and --signers")
    return Graph(*parts, args.signers)


def report(build: dict, results: list, outputs: dict) -> None:
    if build:
        say(f"build: {build['status']} ({build['detail']}) {build['artifact']}")
        if build["status"] != "passed":
            say(outputs["build"].rstrip()[-2000:])
    for result in results:
        say(f"{result['id']}: {result['status']} ({result['detail']})")
        if result["status"] != "passed" and (output := outputs.get(result["id"])):
            say(output.rstrip()[-2000:])


def lint(args) -> int:
    spec, _ = docs.load(args.spec)
    docs.validate_spec(spec)
    print("ready")
    say(f"for a graph, its digest is {docs.digest(docs.encode(spec))}")
    return OK


def discover(args) -> int:
    target = writable(args.draft, args.tree) if args.draft else None
    inventory = adoption.discover(args.tree)
    print(docs.encode(inventory).decode(), end="")
    if target:
        write(target, adoption.draft_spec(inventory, args.id))
    return OK


def adopt(args) -> int:
    target = writable(args.out, args.tree, *filter(None, [args.oracle]))
    require_private_key(args, args.tree)
    spec, _ = docs.load(args.spec)
    document, outputs = adoption.adopt(
        spec, args.tree, args.run, make_bench(args, load_build(args), args.key, target))
    report(document["build_result"], document["checks"], outputs)
    print(document["verdict"], write(target, document, args.key))
    return VERDICT_EXIT[document["verdict"]]


def order(args) -> int:
    target = writable(args.out, args.base, *filter(None, [args.oracle]))
    spec, _ = docs.load(args.spec)
    graph = load_graph(args)
    if bool(graph) != bool(args.node):
        raise docs.Invalid("give both --graph and --node, or neither")
    if args.signers and not graph:
        raise docs.Invalid("--signers is for the evidence of a graph")
    document = core.make_order(
        spec, args.base, args.edit, args.run, args.release,
        make_bench(args, load_build(args), target),
        docs.load(args.after) if args.after else None,
        (graph, args.node) if graph else None)
    for name, status in document["baseline"].items():
        say(f"baseline {name}: {status}")
    print(write(target, document))
    return OK


def show_graph(args) -> int:
    states = Graph(args.graph, args.digest, args.evidence, args.signers).states
    print(docs.encode({"nodes": {
        name: {"state": state.name, "reason": state.reason, **(state.evidence or {}),
               **({"isolation": state.isolation} if state.isolation else {})}
        for name, state in states.items()}}).decode(), end="")
    return REJECTED if any(state.name == "refused" for state in states.values()) else OK


def judge(args, *protected) -> dict:
    document = core.open_order(args.order, args.digest)
    claim, claim_digest = docs.load(args.claim)
    receipt, outputs = core.check_work(
        document, args.digest, args.base, args.candidate, claim, claim_digest,
        reasons(args.skip, "--skip"),
        make_bench(args, document["build"], args.order, args.receipt, *protected))
    for violation in receipt["violations"]:
        say(f"violation: {violation}")
    report(receipt["build"], receipt["checks"], outputs)
    return receipt


def check(args) -> int:
    target = writable(args.receipt, args.base, args.candidate, *filter(None, [args.oracle]))
    require_private_key(args, args.base, args.candidate)
    receipt = judge(args, args.key)
    print(receipt["verdict"], write(target, receipt, args.key))
    if args.isolation == "local":
        say("local mode isolates nothing, so this is a rehearsal and opens no signed gate")
    return VERDICT_EXIT[receipt["verdict"]]


def replay(args) -> int:
    recorded, _ = docs.load(args.receipt)
    docs.validate_receipt(recorded)
    receipt = judge(args)
    if different := sorted(name for name in receipt if receipt[name] != recorded[name]):
        raise docs.Refused(f"the receipt does not match a new run: {', '.join(different)}")
    print("reproduced")
    return OK


def raise_bar(args) -> int:
    target = writable(args.out, args.start, args.to)
    old, new = (docs.load(path)[0] for path in (args.old, args.new))
    if bool(args.from_oracle) != bool(args.to_oracle):
        raise docs.Invalid("give both --from-oracle and --to-oracle, or neither")
    oracles = (args.from_oracle, args.to_oracle) if args.from_oracle else None
    record = ratchet.compare(old, new, (args.start, args.to), oracles, args.scope,
                             reasons(args.exception, "--exception"))
    say(f"added: {', '.join(record['added']) or 'nothing'}")
    for name, exception in record["exceptions"].items():
        say(f"exception: {name} {exception['what']}: {exception['reason']}")
    print(write(target, record, args.key))
    return OK


def export(args) -> int:
    targets = [writable(path, args.tree) for path in (args.package, args.judge)]
    if targets[0].is_relative_to(targets[1]) or targets[1].is_relative_to(targets[0]):
        raise docs.Invalid("--package and --judge must be separate folders")
    plan, _ = docs.load(args.plan)
    spec, _ = docs.load(args.spec)
    *trees, opaque = reconstruction.export(plan, spec, args.tree)
    for name, target, tree in zip(("package", "judge"), targets, trees):
        target.mkdir()
        workspace.write_tree(tree, target)
        print(name, workspace.tree_digest(tree))
    for path in opaque:
        say(f"not text, so a person must check it for leaks: {path}")
    for item in plan.get("shared_contracts", []):
        say(f"shared contract: {item['file']} {item['digest']}: {item['reason']}")
    return OK


def check_portable(args) -> int:
    denied = portable.read_denied(Path(args.deny).read_text()) if args.deny else []
    clean = True
    for path in args.files:
        text = Path(path).read_text()
        for line, kind, found in portable.find(text, denied):
            clean = False
            print(f"{path}:{line}: {kind}: {found}")
        for problem in portable.find_gaps(text) if args.standing else []:
            clean = False
            print(f"{path}: {problem}")
    if clean:
        print("no project details found")
    say("This searches for likely mistakes. It does not show that a text is complete or general.")
    return OK if clean else REJECTED


def probe(args) -> int:
    for action, happened in Isolation("sandbox", [], []).probe().items():
        print(f"{action}: {'allowed' if happened == 'yes' else 'blocked'}")
    return OK


def authorize(args) -> int:
    receipt, receipt_digest = docs.load(args.receipt)
    docs.validate_receipt(receipt)
    document = {"charter": docs.AUTHORIZATION, "action": "release",
                "receipt": receipt_digest, "authorized_by": args.name}
    docs.validate_authorization(document)
    print(write(writable(args.out), document, args.key))
    return OK


def gate(args) -> int:
    document = core.open_order(args.order, args.digest)
    receipt, receipt_digest = docs.load(args.receipt)
    verifier = signing.signer(args.receipt, docs.RECEIPT, args.signers) if args.signers else None
    core.gate(args.action, document, args.digest, receipt, args.candidate, verifier,
              load_graph(args))
    if args.action == "release":
        if not args.authorization:
            raise docs.Refused("release needs a separate authorization for this receipt")
        authorization, _ = docs.load(args.authorization)
        signer = signing.signer(args.authorization, docs.AUTHORIZATION, args.signers)
        core.authorize(authorization, receipt_digest, verifier, signer)
    print(f"{args.action} permitted")
    say(f"receipt signed by: {verifier or 'not established'}; "
        f"checks ran in: {receipt['isolation']['mode']} mode")
    say("Charter does not perform it.")
    return OK


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(
        prog="charter", description=__doc__,
        epilog="TREE is a directory, or REPOSITORY@COMMIT with a full commit id.")
    commands = root.add_subparsers(required=True)

    def add(name, handler, help):
        command = commands.add_parser(name, help=help)
        command.set_defaults(handler=handler)
        return command

    def add_isolation(command):
        command.add_argument("--isolation", choices=("local", "sandbox", "vm"), default="local",
                             help="sandbox and vm are enforced, or refused")
        command.add_argument("--guest", metavar="FOLDER", help="kernel and init for vm isolation")
        command.add_argument("--allow-read", action="append", default=[], metavar="PATH",
                             help="extra folder that sandboxed checks may read, such as a compiler")

        command.add_argument("--oracle", metavar="TREE",
                             help="checks kept outside the project; {oracle} in a check's argv")

    def add_build(command):
        command.add_argument("--build", help="build document; its output is {build} in argv")

    def add_graph(command):
        command.add_argument("--graph", help="graph that this work is one stage of")
        command.add_argument("--graph-digest", help="its digest, kept by whoever approved it")
        command.add_argument("--evidence", metavar="FOLDER",
                             help="signed receipts of finished stages")

    def add_judging(command):
        command.add_argument("order")
        command.add_argument("--digest", required=True,
                             help="order digest, kept by whoever issued it")
        command.add_argument("--base", required=True, metavar="TREE")
        command.add_argument("--candidate", required=True, metavar="TREE")
        command.add_argument("--claim", required=True)
        command.add_argument("--skip", action="append", default=[], metavar="CHECK=REASON",
                             help="leave a check out; the work can then not be accepted")
        add_isolation(command)

    command = add("lint", lint, "is the spec complete, or what must be answered?")
    command.add_argument("spec")

    command = add("discover", discover, "list a project's likely intent, spec and checks")
    command.add_argument("tree", metavar="TREE")
    command.add_argument("--draft", help="also write a draft spec that asks what is missing here")
    command.add_argument("--id", default="project", help="id for the draft spec")

    command = add("adopt", adopt, "record which checks of a finished spec hold today")
    command.add_argument("spec")
    command.add_argument("--tree", required=True, metavar="TREE")
    command.add_argument("--run", action="append", default=[], metavar="CHECK")
    command.add_argument("--out", required=True)
    command.add_argument("--key", help="ssh private key to sign the record with")
    add_isolation(command)
    add_build(command)

    command = add("ratchet", raise_bar, "record a stage that changes only the spec and checks")
    command.add_argument("old", help="spec before the stage")
    command.add_argument("new", help="spec after the stage")
    command.add_argument("--from", dest="start", required=True, metavar="TREE")
    command.add_argument("--to", required=True, metavar="TREE")
    command.add_argument("--from-oracle", metavar="TREE")
    command.add_argument("--to-oracle", metavar="TREE")
    command.add_argument("--scope", action="append", required=True, metavar="PATH",
                         help="path this stage may change: exact, or DIR/**")
    command.add_argument("--exception", action="append", default=[], metavar="NAME=REASON",
                         help="allow a change to an existing guarantee, and record why")
    command.add_argument("--out", required=True)
    command.add_argument("--key", help="ssh private key to sign the record with")

    command = add("order", order, "pin a spec, base and permissions; print the digest")
    command.add_argument("spec")
    command.add_argument("--base", required=True, metavar="TREE", help="where the work starts")
    command.add_argument("--edit", action="append", required=True, metavar="PATH",
                         help="path the work may change: exact, or DIR/**")
    command.add_argument("--run", action="append", required=True, metavar="CHECK",
                         help="check that may be run")
    command.add_argument("--release", choices=("off", "explicit"), default="off",
                         help="explicit: a later, separate authorization may permit release")
    command.add_argument("--after", metavar="RATCHET",
                         help="require the order to start where this ratchet stage ended")
    add_graph(command)
    command.add_argument("--node", metavar="STAGE", help="which stage of the graph this is")
    command.add_argument("--signers", help="ssh allowed-signers file for the evidence")
    command.add_argument("--out", required=True)
    add_isolation(command)
    add_build(command)

    command = add("graph", show_graph, "which stages are accepted, ready or blocked?")
    command.add_argument("graph")
    command.add_argument("--digest", required=True, help="kept by whoever approved the graph")
    command.add_argument("--evidence", required=True, metavar="FOLDER")
    command.add_argument("--signers", required=True, help="ssh allowed-signers file")

    command = add("check", check, "judge a candidate and write a receipt")
    add_judging(command)
    command.add_argument("--receipt", required=True, help="where to write the receipt")
    command.add_argument("--key", help="ssh private key to sign the receipt with")

    command = add("replay", replay, "judge again and require the same receipt")
    add_judging(command)
    command.add_argument("--receipt", required=True, help="the receipt to reproduce")

    command = add("authorize", authorize, "write a signed release authorization for a receipt")
    command.add_argument("receipt")
    command.add_argument("--name", required=True, help="the signer's name in the signers file")
    command.add_argument("--key", required=True, help="ssh private key, not the receipt's")
    command.add_argument("--out", required=True)

    command = add("gate", gate, "is a next step permitted? never performs it")
    command.add_argument("action", choices=("review", "release"))
    command.add_argument("order")
    command.add_argument("receipt")
    command.add_argument("--digest", required=True)
    command.add_argument("--candidate", required=True, metavar="TREE",
                         help="the work about to be reviewed or released")
    command.add_argument("--signers", help="ssh allowed-signers file; requires a signed receipt")
    command.add_argument("--authorization")
    add_graph(command)

    command = add("export", export, "package a project to be rebuilt without its source")
    command.add_argument("plan")
    command.add_argument("spec")
    command.add_argument("--tree", required=True, metavar="TREE")
    command.add_argument("--package", required=True, help="new folder for whoever rebuilds it")
    command.add_argument("--judge", required=True, help="new folder with the withheld checks")

    command = add("portable", check_portable, "look for project details in general text")
    command.add_argument("files", nargs="+", metavar="FILE")
    command.add_argument("--standing", action="store_true",
                         help="also require every section, with adoption inputs unset")
    command.add_argument("--deny", metavar="FILE", help="words to refuse, one per line")

    add("probe", probe, "show whether checks can be isolated on this machine")
    return root


def main(argv=None) -> int:
    args = parser().parse_args(argv)
    try:
        return args.handler(args)
    except docs.NeedsAnswer as error:
        for question in error.questions:
            print(f"question: {question}")
        return NEEDS_ANSWER
    except docs.Refused as error:
        say(f"refused: {error}")
        return REJECTED
    except (docs.Invalid, OSError) as error:
        say(f"invalid: {error}")
        return INVALID
