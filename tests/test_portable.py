"""The standing requirements stay general, and the lint notices when a text does not."""

from test_charter import ROOT, CharterTest

STANDING = ROOT / "templates" / "standing"
NAMES = ["bugs-and-correctness", "performance-and-resource-bounds", "reliability-and-recovery",
         "security-and-privacy", "structure-and-authority"]


class Portable(CharterTest):
    def lint(self, text, *extra):
        path = self.dir / "text.md"
        path.write_text(text)
        return self.charter("portable", path, *extra)

    def test_standing_requirements_pass(self):
        paths = sorted(STANDING.iterdir())
        self.assertEqual([path.stem for path in paths], NAMES)
        code, out = self.charter("portable", *paths, "--standing")
        self.assertEqual((code, out), (0, "no project details found"), self.err)
        self.assertIn("does not show that a text is complete or general", self.err)

    def test_general_text_is_left_alone(self):
        text = ("# A heading\n\nIt ends. Then it starts again: like this.\n\n- An item\n"
                "- \"Quoted\" words, and I agree.\n\n"
                "| Input | Value |\n| --- | --- |\n| Who | Unset |\n")
        self.assertEqual(self.lint(text)[0], 0, self.err)

    def test_project_details_are_found(self):
        cases = {
            "number": ["Retry 3 times.", "Wait thirty seconds.", "Keep ninety percent free.",
                       "Try twice."],
            "path": ["Look in src/server first.", "Look in ~/notes first.", "Edit config.yaml now.",
                     r"Look in C:\\work first."],
            "link or address": ["See https://example.invalid now.", "Ask a@example.invalid now."],
            "code or identifier": ["Call `start` first.", "Set max_size first.", "Use the rowCount.",
                                   "Ask the API."],
            "name": ["This was built for Acme people.", "| Owner | Ask Robin |"],
        }
        for kind, texts in cases.items():
            for text in texts:
                with self.subTest(text):
                    code, out = self.lint(f"A heading\n\n{text}\n")
                    self.assertEqual(code, 1)
                    self.assertRegex(out, rf"(?m)text\.md:3: {kind}: ")

    def test_private_words_can_be_denied_without_publishing_them(self):
        deny = self.dir / "deny.txt"
        deny.write_text("lantern\nblue door\n")
        for text in ("Lantern users matter.", "Use the blue  door."):
            with self.subTest(text):
                self.assertEqual(self.lint(text)[0], 0)
                code, out = self.lint(text, "--deny", deny)
                self.assertEqual(code, 1)
                self.assertIn("denied word", out)

    def test_an_empty_deny_list_is_an_error(self):
        deny = self.dir / "deny.txt"
        deny.write_text("\n")
        self.assertEqual(self.lint("Fine.", "--deny", deny)[0], 2)

    def test_missing_sections_and_filled_inputs_are_found(self):
        good = (STANDING / "bugs-and-correctness.md").read_text()
        self.assertEqual(self.lint(good, "--standing")[0], 0, self.err)
        for change, message in (
            (("## Negative evidence", "## Other evidence"), "missing section: Negative evidence"),
            (("| Unset |", "| Decided |"), "input is not unset"),
            (("## Escalation\n\nStop and ask a person when:\n", "## Escalation\n\n## Receipt\n"),
             "empty section: Escalation"),
        ):
            with self.subTest(message):
                self.assertIn(change[0], good)
                code, out = self.lint(good.replace(*change, 1), "--standing")
                self.assertEqual(code, 1)
                self.assertIn(message, out)
        inputs = good.index("| Where problems")
        self.assertIn("no adoption inputs", self.lint(good[:inputs], "--standing")[1])
