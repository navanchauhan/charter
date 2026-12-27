"""Each test runs `python -m charter` against a disposable copy of the synthetic example.

Charter runs in its own process, so a change to it cannot end a test early or patch it in memory.
"""

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
EXAMPLE = ROOT / "examples" / "slugify"
RUN_ALL = ["--run", "lowercase", "--run", "separators"]


def sha256(path):
    return "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()


class CharterTest(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.dir = Path(scratch.name)
        self.base, self.work = self.dir / "base", self.dir / "work"
        shutil.copytree(EXAMPLE / "base", self.base)
        shutil.copytree(EXAMPLE / "base", self.work)
        self.spec = json.loads((EXAMPLE / "spec.json").read_text())
        self.receipt = self.dir / "receipt.json"

    def charter(self, *args):
        result = subprocess.run(
            [sys.executable, "-m", "charter", *map(str, args)], capture_output=True, text=True,
            env={**os.environ, "PYTHONPATH": str(ROOT / "src")})
        self.err = result.stderr
        return result.returncode, result.stdout.strip()

    def save(self, name, document):
        path = self.dir / name
        path.write_text(json.dumps(document))
        return path

    def order(self, *extra, edit="slugify.py", run=RUN_ALL):
        code, self.digest = self.charter(
            "order", self.save("spec.json", self.spec), "--base", self.base,
            "--edit", edit, *run, "--out", self.dir / "order.json", *extra)
        return code

    def solve(self):
        shutil.copy(EXAMPLE / "solution" / "slugify.py", self.work / "slugify.py")

    def check(self, *extra, result="done", paths=("slugify.py",), digest=None, claim_order=None):
        claim = self.save("claim.json", {
            "charter": "charter/claim/v0", "order": claim_order or self.digest,
            "result": result, "changed_paths": list(paths)})
        self.receipt.unlink(missing_ok=True)
        code, _ = self.charter(
            "check", self.dir / "order.json", "--digest", digest or self.digest,
            "--base", self.base, "--candidate", self.work, "--claim", claim,
            "--receipt", self.receipt, *extra)
        return code

    def read_receipt(self):
        return json.loads(self.receipt.read_text())

    def statuses(self):
        return {check["id"]: check["status"] for check in self.read_receipt()["checks"]}

    def assert_violation(self, code, text):
        self.assertEqual(code, 1, self.err)
        receipt = self.read_receipt()
        self.assertEqual(receipt["verdict"], "rejected")
        self.assertTrue(any(text in v for v in receipt["violations"]), receipt["violations"])
        self.assertEqual(set(self.statuses().values()), {"skipped"})

    def gate(self, action, *extra):
        return self.charter("gate", action, self.dir / "order.json", self.receipt,
                            "--digest", self.digest, "--candidate", self.work, *extra)[0]


class Intent(CharterTest):
    def lint(self):
        return self.charter("lint", self.save("spec.json", self.spec))

    def test_complete_spec_is_ready(self):
        self.assertEqual(self.lint(), (0, "ready"))

    def test_missing_intent_asks_about_this_work(self):
        self.spec["intent"] = " "
        code, out = self.lint()
        self.assertEqual(code, 3)
        self.assertEqual(
            out, "question: What should be true, and for whom, once 'slugify' is done?")

    def test_missing_observable_names_the_behavior(self):
        self.spec["behaviors"][1]["observable"] = ""
        code, out = self.lint()
        self.assertEqual(code, 3)
        self.assertIn("'separators'", out)

    def test_open_question_blocks_the_order(self):
        self.spec["open_questions"] = ["Should accented letters be kept?"]
        self.assertEqual(self.order(), 3)
        self.assertEqual(self.digest, "question: Should accented letters be kept?")
        self.assertFalse((self.dir / "order.json").exists())

    def test_unknown_field_is_an_error(self):
        self.spec["behaviours"] = []
        self.assertEqual(self.lint()[0], 2)

    def test_missing_field_is_an_error(self):
        del self.spec["open_questions"]
        self.assertEqual(self.lint()[0], 2)

    def test_duplicate_field_is_an_error(self):
        path = self.save("spec.json", self.spec)
        path.write_text(path.read_text().replace("{", '{"intent": "Another one.", ', 1))
        self.assertEqual(self.charter("lint", path)[0], 2)
        self.assertIn("duplicate", self.err)


class Orders(CharterTest):
    def test_records_a_failing_baseline_and_release_off(self):
        self.assertEqual(self.order(), 0, self.err)
        order = json.loads((self.dir / "order.json").read_text())
        self.assertEqual(order["baseline"], {"lowercase": "passed", "separators": "failed"})
        self.assertEqual(order["permissions"]["release"], "off")

    def test_refuses_when_nothing_fails_yet(self):
        shutil.copy(EXAMPLE / "solution" / "slugify.py", self.base / "slugify.py")
        self.assertEqual(self.order(), 1)
        self.assertIn("already passes", self.err)

    def test_refuses_edit_scope_that_includes_a_check(self):
        for scope in ("checks/**", "checks/observe.py"):
            with self.subTest(scope):
                self.assertEqual(self.order(edit=scope), 1)
                self.assertIn("judges the work", self.err)

    def test_edit_permission_does_not_imply_run_permission(self):
        self.assertEqual(self.order(run=["--run", "lowercase"]), 1)
        self.assertIn("no permission to run: separators", self.err)

    def test_an_unavailable_check_is_not_a_failing_baseline(self):
        self.spec["checks"][1]["argv"] = ["charter-no-such-program"]
        self.assertEqual(self.order(), 1)
        self.assertIn("baseline unknown: separators was unavailable", self.err)

    def test_rejects_unclear_scopes(self):
        for scope in ("../x", "/etc/**", "src/*.py", "**"):
            with self.subTest(scope):
                self.assertEqual(self.order(edit=scope), 2)

    def test_never_overwrites_an_order(self):
        self.order()
        self.assertEqual(self.order(), 2)

    def test_printed_digest_is_of_the_exact_file(self):
        self.order()
        self.assertEqual(self.digest, sha256(self.dir / "order.json"))


class Work(CharterTest):
    def setUp(self):
        super().setUp()
        self.assertEqual(self.order(), 0, self.err)

    def test_good_work_is_accepted(self):
        self.solve()
        self.assertEqual(self.check(), 0, self.err)
        receipt = self.read_receipt()
        self.assertEqual(receipt["verdict"], "accepted")
        self.assertEqual(receipt["changed"], {"slugify.py": "modified"})
        self.assertEqual(self.statuses(), {"lowercase": "passed", "separators": "passed"})
        self.assertEqual(receipt["isolation"]["mode"], "local")
        self.assertIn("Not isolated", receipt["isolation"]["note"])

    def test_wrong_work_is_rejected_by_the_checks(self):
        (self.work / "slugify.py").write_text("print('hello')\n")
        self.assertEqual(self.check(), 1)
        self.assertEqual(self.statuses(), {"lowercase": "passed", "separators": "failed"})

    def test_exiting_early_with_success_does_not_pass(self):
        (self.work / "slugify.py").write_text("import os\nos._exit(0)\n")
        self.assertEqual(self.check(), 1)
        self.assertEqual(set(self.statuses().values()), {"failed"})

    def test_weakened_check_is_rejected(self):
        self.solve()
        (self.work / "checks/observe.py").write_text("")
        code = self.check(paths=["slugify.py", "checks/observe.py"])
        self.assert_violation(code, "check file modified: checks/observe.py")

    def test_removed_check_is_rejected(self):
        self.solve()
        (self.work / "checks/observe.py").unlink()
        code = self.check(paths=["slugify.py", "checks/observe.py"])
        self.assert_violation(code, "check file removed")

    def test_out_of_scope_file_is_rejected_even_when_declared(self):
        self.solve()
        (self.work / "extra.py").write_text("")
        code = self.check(paths=["slugify.py", "extra.py"])
        self.assert_violation(code, "outside edit scope: extra.py (added)")

    def test_mode_change_counts_as_a_change(self):
        (self.work / "checks/observe.py").chmod(0o755)
        self.assert_violation(self.check(paths=["checks/observe.py"]), "check file modified")

    def test_undeclared_change_is_rejected(self):
        self.solve()
        self.assert_violation(self.check(paths=[]), "claimed paths differ")

    def test_claiming_done_without_a_change_is_rejected(self):
        self.assert_violation(self.check(paths=[]), "claimed done, but nothing changed")

    def test_claiming_no_change_after_a_change_is_rejected(self):
        self.solve()
        self.assert_violation(self.check(result="no_change"), "claimed no change")

    def test_honest_no_change_is_neither_accepted_nor_rejected(self):
        self.assertEqual(self.check(result="no_change", paths=[]), 5)
        self.assertEqual(self.read_receipt()["verdict"], "no_change")
        self.assertEqual(self.gate("review"), 1)

    def test_claim_for_another_order_is_rejected(self):
        self.solve()
        self.assert_violation(self.check(claim_order="sha256:0"), "different order")

    def test_rewritten_order_is_refused_without_a_receipt(self):
        self.solve()
        path = self.dir / "order.json"
        path.write_text(path.read_text().replace('"slugify.py"', '"extra.py"', 1))
        self.assertEqual(self.check(), 1)
        self.assertIn("order digest", self.err)
        self.assertFalse(self.receipt.exists())

    def test_changed_base_is_refused_without_a_receipt(self):
        self.solve()
        (self.base / "checks/observe.py").write_text("")
        self.assertEqual(self.check(), 1)
        self.assertIn("base tree does not match", self.err)
        self.assertFalse(self.receipt.exists())

    def test_requested_skip_is_reported_and_blocks_acceptance(self):
        self.solve()
        self.assertEqual(self.check("--skip", "separators=slow today"), 4)
        self.assertEqual(self.read_receipt()["verdict"], "incomplete")
        self.assertEqual(self.read_receipt()["checks"][1]["detail"], "by request: slow today")
        self.assertEqual(self.gate("review"), 1)

    def test_check_output_is_shown_but_kept_out_of_the_receipt(self):
        (self.work / "slugify.py").write_text("print('synthetic-private-text')\n")
        self.assertEqual(self.check(), 1)
        self.assertIn("synthetic-private-text", self.err)
        self.assertNotIn("synthetic-private-text", self.receipt.read_text())

    def test_malformed_claim_gets_no_receipt(self):
        self.solve()
        self.assertEqual(self.check(result="probably"), 2)
        self.assertFalse(self.receipt.exists())

    def test_symlink_is_refused(self):
        (self.work / "slugify.py").unlink()
        (self.work / "slugify.py").symlink_to(self.base / "slugify.py")
        self.assertEqual(self.check(), 2)

    def test_ignored_directories_are_reported(self):
        self.solve()
        (self.work / "__pycache__").mkdir()
        self.assertEqual(self.check(), 0)
        self.assertEqual(self.read_receipt()["ignored"], ["__pycache__"])

    def test_receipt_cannot_be_written_into_the_work(self):
        self.solve()
        self.receipt = self.work / "receipt.json"
        self.assertEqual(self.check(), 2)
        self.assertFalse(self.receipt.exists())


class CheckResults(CharterTest):
    """The separators check reads its behaviour from a file that the work may edit."""

    def judge(self, code, timeout=20):
        self.spec["checks"][1].update(argv=["python3", "slugify.py", "x"], timeout_s=timeout)
        (self.base / "slugify.py").write_text("raise SystemExit(1)\n")
        self.spec["checks"][0].update(argv=["python3", "-c", "pass"])
        self.assertEqual(self.order(), 0, self.err)
        (self.work / "slugify.py").write_text(code)
        return self.check()

    def test_self_reported_skip_is_not_a_pass(self):
        self.assertEqual(self.judge("raise SystemExit(77)\n"), 4)
        self.assertEqual(self.statuses()["separators"], "skipped")

    def test_timeout_is_not_a_pass(self):
        self.assertEqual(self.judge("import time\ntime.sleep(60)\n", timeout=1), 4)
        self.assertEqual(self.statuses()["separators"], "timed_out")

    def test_check_that_became_unavailable_is_not_a_pass(self):
        tools = self.dir / "tools"
        tools.mkdir()
        tool = tools / "charter-test-tool"
        tool.write_text("#!/bin/sh\nexit 1\n")
        tool.chmod(0o755)
        self.spec["checks"][1]["argv"] = [tool.name]
        with mock.patch.dict(os.environ, PATH=f"{tools}{os.pathsep}{os.environ['PATH']}"):
            self.assertEqual(self.order(), 0, self.err)
            tool.unlink()
            self.solve()
            self.assertEqual(self.check(), 4)
        self.assertEqual(self.statuses()["separators"], "unavailable")

    def test_shell_could_not_run_codes_are_not_a_result(self):
        for code in (126, 127):
            with self.subTest(code):
                (self.dir / "order.json").unlink(missing_ok=True)
                self.assertEqual(self.judge(f"raise SystemExit({code})\n"), 4)
                self.assertEqual(self.statuses()["separators"], "unavailable")

    def test_checks_do_not_see_the_callers_environment(self):
        code = "import os\nraise SystemExit('CHARTER_TEST_SECRET' in os.environ)\n"
        with mock.patch.dict(os.environ, CHARTER_TEST_SECRET="synthetic"):
            self.assertEqual(self.judge(code), 0, self.err)

    def test_checks_cannot_alter_the_candidate_through_their_copy(self):
        code = "open('slugify.py', 'w').close()\nopen('new', 'w').close()\n"
        self.assertEqual(self.judge(code), 0, self.err)
        self.assertEqual((self.work / "slugify.py").read_text(), code)
        self.assertFalse((self.work / "new").exists())


class Gates(CharterTest):
    def accept(self, *extra):
        self.assertEqual(self.order(*extra), 0, self.err)
        self.solve()
        self.assertEqual(self.check(), 0, self.err)

    def authorization(self):
        return self.save("authorization.json", {
            "charter": "charter/authorization/v0", "action": "release",
            "receipt": sha256(self.receipt), "authorized_by": "Example Person"})

    def test_accepted_work_may_go_to_review_but_not_release(self):
        self.accept()
        self.assertEqual(self.gate("review"), 0)
        self.assertEqual(self.gate("release"), 1)
        self.assertIn("release is off", self.err)

    def test_authorization_cannot_override_release_off(self):
        self.accept()
        self.assertEqual(self.gate("release", "--authorization", self.authorization()), 1)

    def test_release_is_refused_without_a_verified_signature(self):
        self.accept("--release", "explicit")
        self.assertEqual(self.gate("release", "--authorization", self.authorization()), 1)
        self.assertIn("release needs a signed receipt", self.err)

    def test_receipt_does_not_open_the_gate_for_later_edits(self):
        self.accept()
        with (self.work / "slugify.py").open("a") as file:
            file.write("# edited after the check\n")
        self.assertEqual(self.gate("review"), 1)
        self.assertIn("different work", self.err)

    def test_receipt_for_another_order_does_not_open_the_gate(self):
        self.accept()
        receipt = self.read_receipt()
        receipt["order"] = "sha256:0"
        self.receipt.write_text(json.dumps(receipt))
        self.assertEqual(self.gate("review"), 1)
        self.assertIn("different order", self.err)

    def test_edited_verdict_does_not_open_the_gate(self):
        self.order()
        self.solve()
        self.check("--skip", "separators=slow today")
        receipt = self.read_receipt()
        receipt["verdict"] = "accepted"
        self.receipt.write_text(json.dumps(receipt))
        self.assertEqual(self.gate("review"), 1)

    def test_receipt_with_a_check_left_out_does_not_open_the_gate(self):
        self.accept()
        receipt = self.read_receipt()
        receipt["checks"].pop()
        self.receipt.write_text(json.dumps(receipt))
        self.assertEqual(self.gate("review"), 1)


class Readme(unittest.TestCase):
    def test_walkthrough_works_as_written(self):
        script = re.search(r"```sh\n(charter\(\).*?)```", (ROOT / "README.md").read_text(), re.S)[1]
        # Use the interpreter under test instead of asking uv for one.
        script = script.replace("uv run --quiet charter", f"'{sys.executable}' -m charter")
        with tempfile.TemporaryDirectory() as temp:
            result = subprocess.run(
                ["sh", "-eu", "-c", script], cwd=ROOT, capture_output=True, text=True,
                env={**os.environ, "TMPDIR": temp, "PYTHONPATH": str(ROOT / "src")})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertRegex(result.stdout, r"^ready\naccepted sha256:\w{64}\nreview permitted\n$")


if __name__ == "__main__":
    unittest.main()
