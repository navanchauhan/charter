"""Rebuilding a synthetic program from its package, judged by checks the rebuilder never saw."""

import json
import shutil
import unittest

from test_charter import ROOT, CharterTest

LENDING = ROOT / "examples" / "lending"
GROUPS = ("text", "json", "format", "older-logs", "errors")

# Prints the one published example whatever it is given.
MEMORIZED = """#!/bin/sh
echo "Extension lead  Tom"
echo "Ladder          Wen"
"""
REFERENCE = """#!/bin/sh
exec python3 "$(dirname "$0")/lending.py" "$@"
"""


class LendingTest(CharterTest):
    def setUp(self):
        super().setUp()
        self.project = self.dir / "project"
        shutil.copytree(LENDING / "project", self.project,
                        ignore=shutil.ignore_patterns("__pycache__"))
        self.plan = json.loads((self.project / ".spec/reconstruction.json").read_text())
        self.spec = json.loads((self.project / ".spec/spec.json").read_text())
        self.package, self.base = self.dir / "package", self.dir / "judge"

    def export(self):
        return self.charter(
            "export", self.save("plan.json", self.plan), self.save("spec.json", self.spec),
            "--tree", self.project, "--package", self.package, "--judge", self.base)[0]


class Export(LendingTest):
    def refused(self, code, reason):
        self.assertEqual(self.export(), code)
        self.assertIn(reason, self.err)
        self.assertFalse(self.package.exists() or self.base.exists())

    def test_package_holds_only_what_was_given(self):
        self.assertEqual(self.export(), 0, self.err)
        files = {p.relative_to(self.package).as_posix()
                 for p in self.package.rglob("*") if p.is_file()}
        self.assertEqual(files, {"reconstruction.json", ".humans/product.md", ".spec/behavior.md",
                                 "fixtures/cupboard.log", "fixtures/cupboard.txt"})
        contract = json.loads((self.package / "reconstruction.json").read_text())
        self.assertEqual([b["id"] for b in contract["behaviors"]], list(GROUPS))
        self.assertNotIn("acceptance", json.dumps(contract))
        self.assertFalse((self.base / "src").exists())

    def test_unanswered_questions_stop_the_export(self):
        self.plan["migrations"] = []
        self.plan["visual_evidence"] = []
        code, out = self.charter(
            "export", self.save("plan.json", self.plan), self.project / ".spec/spec.json",
            "--tree", self.project, "--package", self.package, "--judge", self.base)
        self.assertEqual(code, 3)
        self.assertIn("What existing data or usage must carry over", out)
        self.assertIn("Which file shows what a person should see?", out)

    def test_source_hidden_in_the_checks_is_refused(self):
        shutil.copy(self.project / "src/lending.py", self.project / "acceptance/helper.py")
        self.refused(1, "acceptance/helper.py is a copy of src/lending.py")

    def test_a_passage_of_source_in_the_spec_is_refused(self):
        lines = (self.project / "src/lending.py").read_text().splitlines()
        with (self.project / ".spec/behavior.md").open("a") as file:
            file.write("\n" + "\n".join("    " + line for line in lines[24:32]) + "\n")
        self.refused(1, "repeats part of src/lending.py")

    def test_giving_away_the_checks_is_refused(self):
        self.plan["given"].append("acceptance/**")
        self.refused(1, "both given and withheld")
        self.plan["withheld"].remove("acceptance/**")
        self.refused(1, "is not withheld from the rebuilder")

    def test_checks_that_need_missing_files_are_refused(self):
        self.plan["withheld"].remove("acceptance/**")
        self.refused(1, "which is not exported")

    def test_visual_evidence_must_be_given(self):
        self.plan["visual_evidence"][0]["file"] = "acceptance/cases.json"
        self.refused(1, "visual evidence is not given")


class Rebuild(LendingTest):
    """One order, issued before any program exists, judges every implementation."""

    def setUp(self):
        super().setUp()
        self.assertEqual(self.export(), 0, self.err)
        run = [word for group in GROUPS for word in ("--run", group)]
        self.assertEqual(self.order(edit="program/**", run=run), 0, self.err)
        baseline = json.loads((self.dir / "order.json").read_text())["baseline"]
        self.assertEqual(baseline, dict.fromkeys(GROUPS, "failed"))

    def submit(self, *sources, script=None):
        self.work = self.dir / "rebuilt"
        shutil.copytree(self.base, self.work)
        program = self.work / "program"
        program.mkdir()
        for source in sources:
            shutil.copy(source, program / source.name)
        if script:
            (program / "run").write_text(script)
            (program / "run").chmod(0o755)
        return self.check(paths=[f"program/{p.name}" for p in program.iterdir()])

    @unittest.skipUnless(shutil.which("perl"), "perl is not installed")
    def test_perl_rebuild_is_accepted(self):
        self.assertEqual(self.submit(LENDING / "rebuilds/perl/program/run"), 0, self.err)

    @unittest.skipUnless(shutil.which("node"), "node is not installed")
    def test_javascript_rebuild_is_accepted(self):
        self.assertEqual(self.submit(LENDING / "rebuilds/javascript/program/run"), 0, self.err)

    def test_original_passes_the_same_checks(self):
        code = self.submit(self.project / "src/lending.py", script=REFERENCE)
        self.assertEqual(code, 0, self.err)

    def test_repeating_the_published_example_is_rejected(self):
        self.assertEqual(self.submit(script=MEMORIZED), 1)
        self.assertEqual(set(self.statuses().values()), {"failed"})
