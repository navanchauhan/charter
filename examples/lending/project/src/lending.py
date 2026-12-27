"""Reference implementation. It is never part of an export."""

import json
import sys


class LogError(Exception):
    pass


def replay_log(data):
    holders = {}
    for number, raw in enumerate(data.split(b"\n"), 1):
        try:
            entry = raw.decode("utf-8").removesuffix("\r").strip(" \t")
        except UnicodeDecodeError:
            raise LogError(f"line {number}: cannot read") from None
        if not entry or entry.startswith("#"):
            continue
        separator = ";" if ";" in entry and "," not in entry else ","
        verb, *names = [part.strip(" \t") for part in entry.split(separator)]
        if not all(names) or (verb, len(names)) not in {("out", 2), ("in", 1)}:
            raise LogError(f"line {number}: cannot read")
        if verb == "out":
            if names[0] in holders:
                raise LogError(f"line {number}: {names[0]} is already out")
            holders[names[0]] = names[1]
        elif holders.pop(names[0], None) is None:
            raise LogError(f"line {number}: {names[0]} is not out")
    return sorted(holders.items())


def render(loans, as_json):
    if as_json:
        return json.dumps([{"item": item, "person": person} for item, person in loans])
    if not loans:
        return "Nothing is out."
    width = max(len(item) for item, _ in loans)
    return "\n".join(f"{item:<{width}}  {person}" for item, person in loans)


def main(arguments):
    if arguments not in ([], ["--json"]):
        print("usage: run [--json]", file=sys.stderr)
        return 2
    try:
        loans = replay_log(sys.stdin.buffer.read())
    except LogError as problem:
        sys.stderr.buffer.write(f"{problem}\n".encode())
        return 2
    sys.stdout.buffer.write((render(loans, bool(arguments)) + "\n").encode())
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
