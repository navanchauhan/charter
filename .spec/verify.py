"""Run the tests behind Charter's guarantees.

With test names, run just those tests: this is how spec.json calls it, once per guarantee.
Without arguments, run every guarantee in spec.json and print one line for each.

Exit codes follow the contract: 0 passed, 77 something was skipped, 1 anything else.
"""

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests"))


def full(name: str) -> str:
    """Class.test is short for test_charter.Class.test."""
    return name if name.count(".") == 2 else f"test_charter.{name}"


def run(names: list[str]) -> int:
    suite = unittest.defaultTestLoader.loadTestsFromNames(map(full, names))
    result = unittest.TextTestRunner(verbosity=0).run(suite)
    if not result.wasSuccessful() or result.testsRun != len(names):
        return 1
    return 77 if result.skipped else 0


def main() -> int:
    if len(sys.argv) > 1:
        return run(sys.argv[1:])
    spec = json.loads((ROOT / ".spec" / "spec.json").read_text())
    worst = 0
    for check in spec["checks"]:
        names = check["argv"][2:]
        code = run(names)
        status = {0: "passed", 77: "skipped"}.get(code, "failed")
        print(f"{check['id']}: {status} ({len(names)} tests)", flush=True)
        worst = 1 if 1 in (worst, code) else max(worst, code)
    return worst


raise SystemExit(main())
