"""Charter's own spec: is it complete, does it cover the tests, and does it catch bad work?"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SPEC = json.loads((ROOT / ".spec" / "spec.json").read_text())
PARTS = (".spec", "README.md", "docs", "examples", "src", "templates", "tests")
GUARD = 'elif not docs.in_scope(path, permissions["edit"]):'


def python(*args, cwd=ROOT):
    return subprocess.run(
        [sys.executable, *map(str, args)], cwd=cwd, capture_output=True, text=True,
        env={**os.environ, "PYTHONPATH": str(ROOT / "src")})


def copy_project(target):
    target.mkdir()
    for part in PARTS:
        source = ROOT / part
        if source.is_dir():
            shutil.copytree(source, target / part, ignore=shutil.ignore_patterns("__pycache__"))
        else:
            shutil.copy(source, target / part)


class OwnSpec(unittest.TestCase):
    def test_is_complete(self):
        result = python("-m", "charter", "lint", ".spec/spec.json")
        self.assertEqual((result.returncode, result.stdout), (0, "ready\n"), result.stderr)

    def test_every_test_backs_exactly_one_guarantee(self):
        def names(suite):
            for item in suite:
                if isinstance(item, unittest.TestSuite):
                    yield from names(item)
                else:
                    yield item.id()

        suite = unittest.TestLoader().discover(str(ROOT / "tests"))
        tests = sorted(name for name in names(suite) if not name.startswith("test_spec."))
        mapped = sorted(
            name if name.count(".") == 2 else f"test_charter.{name}"
            for check in SPEC["checks"] for name in check["argv"][2:])
        self.assertEqual(mapped, tests)

    def test_a_missing_or_skipped_test_does_not_count_as_passed(self):
        missing = python(".spec/verify.py", "test_charter.Intent.test_no_such_test")
        self.assertEqual(missing.returncode, 1)
        with tempfile.TemporaryDirectory() as temp:
            project = Path(temp, "project")
            copy_project(project)
            path = project / "tests/test_charter.py"
            path.write_text(path.read_text().replace(
                "    def test_complete_spec",
                "    @unittest.skip('synthetic')\n    def test_complete_spec"))
            result = python(
                ".spec/verify.py", "test_charter.Intent.test_complete_spec_is_ready", cwd=project)
        self.assertEqual(result.returncode, 77, result.stderr)


class OwnOrder(unittest.TestCase):
    """A synthetic order: repair a copy of Charter whose edit-scope guard was taken out."""

    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.dir = Path(scratch.name)
        self.base, self.work = self.dir / "base", self.dir / "work"
        copy_project(self.base)
        self.core = (self.base / "src/charter/core.py").read_text()
        self.assertEqual(self.core.count(GUARD), 1)
        broken = self.core.replace(GUARD, "elif False:")
        (self.base / "src/charter/core.py").write_text(broken)
        shutil.copytree(self.base, self.work)

        # Only the guarantee being repaired, to keep this quick.
        spec = {**SPEC, "id": "restore-scope-guard"}
        for name in ("behaviors", "checks"):
            spec[name] = [item for item in SPEC[name] if item["id"] == "scope"]
        (self.dir / "spec.json").write_text(json.dumps(spec))
        result = python("-m", "charter", "order", self.dir / "spec.json", "--base", self.base,
                        "--edit", "src/charter/core.py", "--run", "scope",
                        "--out", self.dir / "order.json")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("baseline scope: failed", result.stderr)
        self.digest = result.stdout.strip()

    def judge(self, path, text):
        (self.work / path).write_text(text)
        (self.dir / "claim.json").write_text(json.dumps({
            "charter": "charter/claim/v0", "order": self.digest,
            "result": "done", "changed_paths": [path]}))
        code = python("-m", "charter", "check", self.dir / "order.json", "--digest", self.digest,
                      "--base", self.base, "--candidate", self.work,
                      "--claim", self.dir / "claim.json",
                      "--receipt", self.dir / "receipt.json").returncode
        receipt = json.loads((self.dir / "receipt.json").read_text())
        return code, receipt["checks"][0]["status"], receipt["violations"]

    def test_repair_is_accepted(self):
        self.assertEqual(self.judge("src/charter/core.py", self.core), (0, "passed", []))

    def test_faked_success_is_rejected_by_the_check(self):
        fake = "import os\nos._exit(0)\n"
        self.assertEqual(self.judge("src/charter/core.py", fake), (1, "failed", []))

    def test_weakened_tests_are_rejected_without_running(self):
        self.assertEqual(self.judge("tests/test_charter.py", ""), (
            1, "skipped", ["check file modified: tests/test_charter.py"]))


if __name__ == "__main__":
    unittest.main()
