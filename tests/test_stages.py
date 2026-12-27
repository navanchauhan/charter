"""Checks kept outside the project, offline builds, and raising the bar in stages."""

import json
import shutil
import unittest

from test_charter import EXAMPLE, RUN_ALL, sha256
from test_trust import SOLUTION, Commits, needs_sandbox

# Stands in for a compiler: turns the source into one self-contained program.
BUILD = """set -e
grep -q sys.argv slugify.py
{ echo '#!/usr/bin/env python3'; cat slugify.py; } > "$CHARTER_OUT/slugify"
chmod +x "$CHARTER_OUT/slugify"
"""
ORACLE = """import subprocess, sys
program, title, expected = sys.argv[1:]
result = subprocess.run([program, title], capture_output=True, text=True)
sys.exit(0 if result.stdout == expected + "\\n" else f"got {result.stdout!r}")
"""


class Outside(Commits):
    """The project holds only source. A separate oracle judges the program built from it."""

    def setUp(self):
        super().setUp()
        self.oracle = self.dir / "oracle"
        self.oracle.mkdir()
        (self.oracle / "judge.py").write_text(ORACLE)
        shutil.rmtree(self.repo / "checks")
        self.base = f"{self.repo}@{self.commit()}"
        for check in self.spec["checks"]:
            check["files"] = []
            check["argv"] = ["python3", "{oracle}/judge.py", "{build}/slugify", *check["argv"][2:]]
        self.build = self.save("build.json", {
            "charter": "charter/build/v0", "argv": ["sh", "-c", BUILD], "timeout_s": 20})

    def order(self, *extra, **options):
        return super().order("--oracle", self.oracle, "--build", self.build, *extra, **options)

    def check(self, *extra, **options):
        return super().check("--oracle", self.oracle, *extra, **options)


class Oracle(Outside):
    def test_right_and_wrong_programs_are_told_apart(self):
        self.assertEqual(self.order(), 0, self.err)
        self.submit()
        self.assertEqual(self.check(), 0, self.err)
        self.assertEqual(self.gate("review"), 0, self.err)
        self.submit("import sys\nprint(sys.argv[1].lower().replace(' ', '-'))\n")
        self.assertEqual(self.check(), 1)
        self.assertEqual(self.statuses(), {"lowercase": "passed", "separators": "failed"})
        self.assertEqual(self.read_receipt()["build"]["status"], "passed")

    def test_changed_oracle_is_refused_without_a_receipt(self):
        self.assertEqual(self.order(), 0, self.err)
        self.submit()
        (self.oracle / "judge.py").write_text("")
        self.assertEqual(self.check(), 1)
        self.assertIn("oracle does not match", self.err)
        self.assertFalse(self.receipt.exists())

    def test_check_that_needs_an_oracle_is_refused_without_one(self):
        self.assertEqual(Commits.order(self, "--build", self.build), 2)
        self.assertIn("needs --oracle", self.err)

    def test_receipt_for_another_oracle_does_not_open_the_gate(self):
        self.assertEqual(self.order(), 0, self.err)
        self.submit()
        self.assertEqual(self.check(), 0, self.err)
        self.receipt.write_text(json.dumps({**self.read_receipt(), "oracle": {}}))
        self.assertEqual(self.gate("review"), 1)
        self.assertIn("oracle and build", self.err)

    @needs_sandbox
    def test_work_cannot_change_the_oracle_or_its_own_build(self):
        attack = ("import pathlib, sys\n"
                  "here = pathlib.Path(__file__).resolve()\n"
                  "for path in (here, here.parents[1] / 'oracle/judge.py'):\n"
                  "    try:\n        path.write_text('')\n"
                  "    except PermissionError:\n        continue\n"
                  "    raise SystemExit('changed')\n")
        isolated = ("--isolation", "sandbox")
        self.assertEqual(self.order(*isolated), 0, self.err)
        self.submit(attack + SOLUTION.read_text())
        self.assertEqual(self.check(*isolated), 0, self.err)


class Builds(Outside):
    def setUp(self):
        super().setUp()
        self.assertEqual(self.order(), 0, self.err)

    def artifact(self):
        return self.read_receipt()["build"]["artifact"]

    def test_artifact_is_named_by_its_content(self):
        self.submit()
        self.assertEqual(self.check(), 0, self.err)
        first = self.artifact()
        self.assertRegex(first, r"^sha256:\w{64}$")
        self.commit()
        self.assertEqual(self.check(), 0, self.err)
        self.assertEqual(self.artifact(), first)
        self.submit(SOLUTION.read_text() + "# different\n")
        self.assertEqual(self.check(), 0, self.err)
        self.assertNotEqual(self.artifact(), first)

    def test_failed_build_is_rejected_and_its_checks_are_not_called_failed(self):
        self.submit("nothing to build\n")
        self.assertEqual(self.check(), 1)
        self.assertEqual(self.read_receipt()["build"]["status"], "failed")
        self.assertEqual(set(self.statuses().values()), {"unavailable"})

    def test_build_that_leaves_nothing_is_a_failure(self):
        self.build.write_text(json.dumps({
            "charter": "charter/build/v0", "argv": ["true"], "timeout_s": 20}))
        (self.dir / "order.json").unlink()
        self.assertEqual(self.order(), 1)
        self.assertIn("the build gave no program (failed)", self.err)

    @needs_sandbox
    def test_build_is_offline_and_sees_only_what_it_is_given(self):
        secret = self.dir / "secret"
        secret.write_text("synthetic")
        script = (f"! cat '{secret}' && ! ls '{self.dir}' && ! nc -z -w 2 127.0.0.1 22 && "
                  f"echo x > in-project && {BUILD}")
        self.build.write_text(json.dumps({
            "charter": "charter/build/v0", "argv": ["sh", "-c", script], "timeout_s": 20}))
        (self.dir / "order.json").unlink()
        self.assertEqual(self.order("--isolation", "sandbox"), 0, self.err)
        self.submit()
        self.assertEqual(self.check("--isolation", "sandbox"), 0, self.err)


class Stages(Commits):
    """History in which the spec and checks are raised first, and the work follows."""

    def setUp(self):
        super().setUp()
        self.new = json.loads(json.dumps(self.spec))
        self.new["behaviors"].append({
            "id": "digits", "observable": "Numbers are kept.", "check": "digits"})
        self.new["checks"].append({
            "id": "digits", "argv": ["python3", "checks/digits.py"],
            "files": ["checks/digits.py"], "timeout_s": 20})

    def raise_bar(self, *extra, out="ratchet.json", old=None, digits=True):
        if digits:
            (self.repo / "checks/digits.py").write_text(
                "import subprocess, sys\n"
                "run = subprocess.run([sys.executable, 'slugify.py', 'Top 10!'],\n"
                "                     capture_output=True, text=True)\n"
                "sys.exit(run.stdout != 'top-10\\n')\n")
        self.raised = f"{self.repo}@{self.commit()}"
        (self.dir / out).unlink(missing_ok=True)
        code, _ = self.charter(
            "ratchet", self.save("old.json", old or self.spec), self.save("new.json", self.new),
            "--from", self.base, "--to", self.raised, "--scope", "checks/**",
            "--out", self.dir / out, *extra)
        return code

    def follow(self, base):
        self.spec, self.base = self.new, base
        (self.dir / "order.json").unlink(missing_ok=True)
        return self.order("--after", self.dir / "ratchet.json",
                          run=[*RUN_ALL, "--run", "digits"])

    def test_history_is_replayed_stage_by_stage(self):
        self.assertEqual(self.raise_bar(), 0, self.err)
        record = json.loads((self.dir / "ratchet.json").read_text())
        self.assertEqual((record["added"], record["exceptions"]), (["digits"], {}))
        self.assertEqual(self.follow(self.raised), 0, self.err)
        order = json.loads((self.dir / "order.json").read_text())
        self.assertEqual(order["ratchet"], sha256(self.dir / "ratchet.json"))
        self.submit()
        self.assertEqual(self.check(), 0, self.err)

        # The next stage starts from the accepted work, and may not drop what it added.
        self.base = self.work
        old, self.new = self.new, json.loads((EXAMPLE / "spec.json").read_text())
        self.assertEqual(self.raise_bar(out="second.json", old=old, digits=False), 1)
        self.assertIn("behavior:digits (removed)", self.err)

    def test_doing_the_work_in_the_spec_stage_is_refused(self):
        shutil.copy(SOLUTION, self.repo / "slugify.py")
        self.assertEqual(self.raise_bar(), 1)
        self.assertIn("may only change the spec and checks, not: slugify.py", self.err)

    def test_loosening_a_guarantee_is_refused(self):
        def reword():
            self.new["behaviors"][0]["observable"] = "Prints something."

        def recommand():
            self.new["checks"][1]["argv"] = ["true"]

        def unlist():
            self.new["checks"][1]["files"] = ["checks/digits.py"]

        def empty():
            (self.repo / "checks/observe.py").write_text("")

        for change, name in ((reword, "behavior:lowercase (changed)"),
                             (recommand, "check:separators (changed)"),
                             (unlist, "check:separators (changed)"),
                             (empty, "file:checks/observe.py (modified)")):
            with self.subTest(change.__name__):
                saved = json.dumps(self.new)
                change()
                self.assertEqual(self.raise_bar(), 1)
                self.assertIn(name, self.err)
                self.new = json.loads(saved)

    def test_an_exception_must_be_named_and_is_recorded(self):
        self.new["checks"][1]["timeout_s"] = 30
        self.assertEqual(self.raise_bar("--exception", "check:separators"), 2)
        self.assertEqual(self.raise_bar("--exception", "check:other=why"), 1)
        self.assertEqual(self.raise_bar("--exception", "check:separators=slow machine"), 0)
        record = json.loads((self.dir / "ratchet.json").read_text())
        self.assertEqual(record["exceptions"], {
            "check:separators": {"what": "changed", "reason": "slow machine"}})

    def test_order_must_start_where_the_stage_ended(self):
        self.assertEqual(self.raise_bar(), 0, self.err)
        self.assertEqual(self.follow(f"{self.repo}@{self.commit()}"), 1)
        self.assertIn("does not start where the ratchet stage ended", self.err)
        self.new["intent"] = "Something else."
        self.assertEqual(self.follow(self.raised), 1)
        self.assertIn("spec is not the one", self.err)

    def test_changed_oracle_counts_as_a_changed_check(self):
        before, after = self.dir / "before", self.dir / "after"
        for folder in (before, after):
            folder.mkdir()
            (folder / "judge.py").write_text(ORACLE)
        for spec in (self.spec, self.new):
            spec["checks"][1].update(argv=["python3", "{oracle}/judge.py"], files=[])
        self.assertEqual(self.raise_bar(), 2)
        oracles = ("--from-oracle", before, "--to-oracle", after)
        (after / "more.py").write_text("")
        self.assertEqual(self.raise_bar(*oracles), 0, self.err)
        (after / "judge.py").write_text("")
        self.assertEqual(self.raise_bar(*oracles), 1)
        self.assertIn("oracle:judge.py (modified)", self.err)


if __name__ == "__main__":
    unittest.main()
