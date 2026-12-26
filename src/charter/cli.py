"""Command line. Results go to stdout, explanations to stderr."""

import argparse
import sys
from pathlib import Path

from charter import core
from charter import documents as docs

OK, REJECTED, INVALID, NEEDS_ANSWER, INCOMPLETE, NO_CHANGE = range(6)
VERDICT_EXIT = {
    "accepted": OK, "rejected": REJECTED, "incomplete": INCOMPLETE, "no_change": NO_CHANGE,
}


def say(message: str) -> None:
    print(message, file=sys.stderr)


def writable(path: str, *trees: str) -> Path:
    """Refuse to overwrite a document or to write into a tree that is being judged."""
    target = Path(path).resolve()
    if target.exists():
        raise docs.Invalid(f"{path} already exists")
    if not target.parent.is_dir():
        raise docs.Invalid(f"{target.parent} is not a directory")
    for tree in trees:
        if target.is_relative_to(Path(tree).resolve()):
            raise docs.Invalid(f"{path} is inside {tree}; keep documents outside the work")
    return target


def write(target: Path, document: dict) -> str:
    data = docs.encode(document)
    with target.open("xb") as file:
        file.write(data)
    return docs.digest(data)


def lint(args) -> int:
    spec, _ = docs.load(args.spec)
    docs.validate_spec(spec)
    print("ready")
    return OK


def order(args) -> int:
    target = writable(args.out, args.base)
    spec, _ = docs.load(args.spec)
    document = core.make_order(spec, args.base, args.edit, args.run, args.release)
    for name, status in document["baseline"].items():
        say(f"baseline {name}: {status}")
    print(write(target, document))
    return OK


def check(args) -> int:
    target = writable(args.receipt, args.base, args.candidate)
    skip = {}
    for entry in args.skip:
        name, _, reason = entry.partition("=")
        if not reason:
            raise docs.Invalid("--skip needs CHECK=REASON")
        skip[name] = reason
    document = core.open_order(args.order, args.digest)
    claim, _ = docs.load(args.claim)
    receipt, outputs = core.check_work(
        document, args.digest, args.base, args.candidate, claim, skip
    )
    for violation in receipt["violations"]:
        say(f"violation: {violation}")
    for result in receipt["checks"]:
        say(f"{result['id']}: {result['status']} ({result['detail']})")
        if result["status"] != "passed" and (output := outputs.get(result["id"])):
            say(output.rstrip()[-2000:])
    receipt_digest = write(target, receipt)
    print(receipt["verdict"], receipt_digest)
    return VERDICT_EXIT[receipt["verdict"]]


def gate(args) -> int:
    document = core.open_order(args.order, args.digest)
    receipt, receipt_digest = docs.load(args.receipt)
    authorization = docs.load(args.authorization)[0] if args.authorization else None
    core.gate(args.action, document, args.digest, receipt, receipt_digest, authorization)
    print(f"{args.action} permitted")
    say("Charter does not perform it.")
    return OK


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(prog="charter", description=__doc__)
    commands = root.add_subparsers(required=True)

    command = commands.add_parser("lint", help="is the spec complete, or what must be answered?")
    command.add_argument("spec")
    command.set_defaults(handler=lint)

    command = commands.add_parser("order", help="pin a spec, base and permissions; print the digest")
    command.add_argument("spec")
    command.add_argument("--base", required=True, help="tree the work starts from")
    command.add_argument("--edit", action="append", required=True, metavar="PATH",
                         help="path the work may change: exact, or DIR/**")
    command.add_argument("--run", action="append", required=True, metavar="CHECK",
                         help="check that may be run")
    command.add_argument("--release", choices=("off", "explicit"), default="off",
                         help="explicit: a later, separate authorization may permit release")
    command.add_argument("--out", required=True)
    command.set_defaults(handler=order)

    command = commands.add_parser("check", help="judge a candidate tree and write a receipt")
    command.add_argument("order")
    command.add_argument("--digest", required=True, help="order digest, kept by whoever issued it")
    command.add_argument("--base", required=True)
    command.add_argument("--candidate", required=True)
    command.add_argument("--claim", required=True)
    command.add_argument("--skip", action="append", default=[], metavar="CHECK=REASON",
                         help="leave a check out; the work can then not be accepted")
    command.add_argument("--receipt", required=True, help="where to write the receipt")
    command.set_defaults(handler=check)

    command = commands.add_parser("gate", help="is a next step permitted? never performs it")
    command.add_argument("action", choices=("review", "release"))
    command.add_argument("order")
    command.add_argument("receipt")
    command.add_argument("--digest", required=True)
    command.add_argument("--authorization")
    command.set_defaults(handler=gate)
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
