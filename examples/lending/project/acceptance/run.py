"""Judge program/run from outside, one group of cases at a time. Any language can supply it."""

import json
import subprocess
import sys
from pathlib import Path

FOLDER = Path(__file__).resolve().parent
PROGRAM = FOLDER.parent / "program" / "run"


def problem(case):
    log = case["log"].encode() + bytes.fromhex(case.get("append_hex", ""))
    result = subprocess.run([PROGRAM, *case.get("args", [])], input=log, capture_output=True,
                            timeout=10)
    error = case.get("error")
    if result.returncode != (2 if error else 0):
        return f"exit code {result.returncode}"
    if result.stderr.decode() != (f"{error}\n" if error else ""):
        return f"standard error {result.stderr!r}"
    output = result.stdout.decode()
    if "json" in case:
        if not output.endswith("\n") or json.loads(output) != case["json"]:
            return f"standard output {output!r}"
    elif output != case.get("text", ""):
        return f"standard output {output!r}"
    return None


def main():
    cases = json.loads((FOLDER / "cases.json").read_text())[sys.argv[1]]
    failed = 0
    for case in cases:
        try:
            found = problem(case)
        except (OSError, ValueError, subprocess.TimeoutExpired) as error:
            found = type(error).__name__
        if found:
            failed += 1
            print(f"{case['name']}: {found}")
    return 1 if failed or not cases else 0


sys.exit(main())
