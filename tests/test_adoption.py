"""Adopting a synthetic project that has its own layout, words and test command."""

import json
import re
import unittest

from test_charter import ROOT, CharterTest

OLD_PROJECT = {
    "docs/product-notes.md": "People want to know if a number is even.\n",
    "docs/api-spec.md": "even.sh prints yes or no.\n",
    "even.sh": '[ $(($1 % 2)) = 0 ] && echo yes || echo no\n',
    "tests/even_test.sh": '[ "$(sh even.sh 4)" = yes ] && [ "$(sh even.sh 3)" = no ]\n',
    "tests/zero_test.sh": '[ "$(sh even.sh 0)" = yes ]\n',
    "Makefile": "check:\n\tsh tests/even_test.sh\n\ttouch it-was-run\n",
}


class Adoption(CharterTest):
    def setUp(self):
        super().setUp()
        self.old = self.dir / "old"
        for name, text in OLD_PROJECT.items():
            path = self.old / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)
        self.spec = {
            "charter": "charter/spec/v0", "id": "even", "open_questions": [],
            "intent": "People can tell whether a number is even.",
            "behaviors": [
                {"id": name, "check": name, "observable": f"even.sh gives the right word: {name}."}
                for name in ("even", "zero")],
            "checks": [
                {"id": name, "argv": ["sh", f"tests/{name}_test.sh"], "timeout_s": 20,
                 "files": [f"tests/{name}_test.sh", "docs/api-spec.md"]}
                for name in ("even", "zero")]}

    def files(self):
        return {p.relative_to(self.old).as_posix(): p.read_text()
                for p in self.old.rglob("*") if p.is_file()}

    def adopt(self, *extra, run=("even", "zero")):
        code, _ = self.charter(
            "adopt", self.save("spec.json", self.spec), "--tree", self.old,
            *[word for name in run for word in ("--run", name)],
            "--out", self.dir / "adoption.json", *extra)
        return code, json.loads((self.dir / "adoption.json").read_text())

    def test_discovery_finds_existing_files_and_runs_nothing(self):
        (self.old / "link").symlink_to("even.sh")
        code, out = self.charter("discover", self.old)
        self.assertEqual(code, 0, self.err)
        found = json.loads(out)
        self.assertEqual(found["intent"], ["docs/product-notes.md"])
        self.assertEqual(found["spec"], ["docs/api-spec.md"])
        self.assertEqual(found["checks"], ["tests/even_test.sh", "tests/zero_test.sh"])
        self.assertEqual((found["commands"], found["other_files"]), (["Makefile"], 1))
        self.assertEqual(found["unsupported"], ["link"])
        self.assertFalse((self.old / "it-was-run").exists())

    def test_draft_asks_about_what_was_found(self):
        draft = self.dir / "draft.json"
        self.assertEqual(self.charter("discover", self.old, "--draft", draft)[0], 0, self.err)
        code, out = self.charter("lint", draft)
        self.assertEqual(code, 3)
        self.assertIn("docs/product-notes.md", out)
        self.assertIn("tests/even_test.sh", out)

    def test_existing_checks_are_adopted_without_changing_the_project(self):
        code, record = self.adopt()
        self.assertEqual((code, record["verdict"]), (0, "holds"), self.err)
        self.assertEqual(self.files(), OLD_PROJECT)

    def test_a_broken_guarantee_is_recorded_as_not_holding(self):
        (self.old / "even.sh").write_text("echo yes\n")
        code, record = self.adopt()
        self.assertEqual((code, record["verdict"]), (1, "does_not_hold"))
        self.assertEqual([c["status"] for c in record["checks"]], ["failed", "passed"])

    def test_a_check_without_permission_is_reported_as_skipped(self):
        code, record = self.adopt(run=("even",))
        self.assertEqual((code, record["verdict"]), (4, "incomplete"))
        self.assertEqual(record["checks"][1]["detail"], "no permission to run")

    def test_an_adoption_record_does_not_open_the_gate(self):
        self.adopt()
        self.spec = json.loads((ROOT / "examples/slugify/spec.json").read_text())
        self.assertEqual(self.order(), 0, self.err)
        self.receipt = self.dir / "adoption.json"
        self.assertEqual(self.gate("review"), 2)


class Templates(unittest.TestCase):
    def test_standing_requirements_contain_no_project_details(self):
        templates = sorted((ROOT / "templates").glob("*.md"))
        self.assertEqual([t.stem for t in templates],
                         ["change", "evidence", "intent", "permissions", "reconstruction"])
        for template in templates:
            with self.subTest(template.name):
                text = template.read_text()
                # Digits would be thresholds or versions; the rest would be paths, code or links.
                self.assertIsNone(re.search(r"[0-9/\\`<>@]|\.\w", text))
                self.assertNotIn("charter", text.lower())
                fields = text.split("## Adoption fields")[1]
                rows = [row for row in fields.splitlines() if row.startswith("| ")][2:]
                self.assertTrue(rows)
                for row in rows:
                    self.assertRegex(row, r"^\| [^|]+ \| \|$")
