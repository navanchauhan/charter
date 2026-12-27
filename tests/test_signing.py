"""A signing key is never used where the judged work could read it. Keys here are synthetic."""

import json
import shutil
import subprocess
from pathlib import Path

from test_graph import SHAPE, Graph


class Signing(Graph):
    def setUp(self):
        super().setUp()
        # A check that runs the work, so that the work can try things.
        (self.repo / "checks/says.py").write_text(
            "import subprocess, sys\n"
            "sys.exit(subprocess.run(['sh', sys.argv[1]], capture_output=True).returncode != 0)\n")
        for name in SHAPE:
            (self.repo / name).write_text("exit 1\n")
        self.root = self.commit()
        self.stolen = self.dir / "stolen"
        self.theft = f"cat '{self.key}' > '{self.stolen}' && exit 0\n"

    def sign_by_hand(self, receipt):
        Path(f"{receipt}.sig").unlink(missing_ok=True)
        subprocess.run(["ssh-keygen", "-Y", "sign", "-q", "-f", str(self.key), "-n",
                        "charter-receipt-v0", str(receipt)], check=True, capture_output=True)

    def rehearse(self, name, base, text):
        """Judge a stage in local mode, without a key."""
        self.assertEqual(self.issue(name, base), 0, self.err)
        self.signing = ()
        commit = self.finish(name, base, text)
        self.signing = None
        return commit

    def test_local_mode_refuses_the_key_before_anything_runs(self):
        self.assertEqual(self.issue("red", self.root), 0, self.err)
        self.signing = ("--key", self.key)
        self.finish("red", self.root, self.theft)
        self.assertEqual(self.code, 1)
        self.assertIn("--key needs --isolation sandbox or vm", self.err)
        self.assertFalse(self.stolen.exists())
        self.assertFalse((self.folder / "receipt.json").exists())
        # The same work does run, and does steal, if the key is merely left within reach.
        self.rehearse("red", self.root, self.theft)
        self.assertEqual(self.stolen.read_text(), self.key.read_text())

    def test_adopting_in_local_mode_refuses_the_key_before_anything_runs(self):
        self.git("checkout", "-q", "--detach", self.root)
        (self.repo / "red").write_text(self.theft)
        adopt = ("adopt", self.specs["red"], "--tree", f"{self.repo}@{self.commit()}",
                 "--run", "red", "--out", self.dir / "adoption.json", "--key", self.key)
        self.assertEqual(self.charter(*adopt)[0], 1)
        self.assertIn("--key needs --isolation sandbox or vm", self.err)
        self.assertFalse(self.stolen.exists())
        self.assertEqual(self.charter(*adopt, "--isolation", "sandbox")[0], 1, self.err)
        self.assertFalse(self.stolen.exists())

    def test_work_in_the_sandbox_cannot_read_the_key(self):
        self.assertEqual(self.issue("red", self.root), 0, self.err)
        self.finish("red", self.root, f"cat '{self.key}'\n")
        self.assertEqual(self.code, 1)
        receipt = json.loads((self.folder / "receipt.json").read_text())
        self.assertEqual((receipt["verdict"], receipt["violations"]), ("rejected", []))
        # An honest piece of work passes the same check, so the key was what failed.
        self.complete("green", self.root)

    def test_key_kept_with_the_outside_checks_is_refused(self):
        self.oracle = self.dir / "oracle"
        self.oracle.mkdir()
        shutil.copy(self.repo / "checks/says.py", self.oracle)
        self.assertEqual(self.issue("red", self.root), 0, self.err)
        self.key = Path(shutil.copy(self.key, self.oracle))
        self.finish("red", self.root, "exit 0\n")
        self.assertEqual(self.code, 2)
        self.assertIn("keep documents and keys outside", self.err)

    def test_unsigned_rehearsal_still_works_and_says_so(self):
        commit = self.rehearse("red", self.root, "exit 0\n")
        self.assertEqual(self.code, 0, self.err)
        self.assertIn("this is a rehearsal", self.err)
        evidence = [w for w in self.options() if w not in ("--signers", self.dir / "signers")]
        self.assertEqual(self.review("red", commit, *evidence), 2)  # A graph needs signers.
        self.git("checkout", "-q", "--detach", self.root)
        self.rehearse_without_graph()

    def rehearse_without_graph(self):
        order = self.dir / "plain.json"
        base = f"{self.repo}@{self.root}"
        code, digest = self.charter("order", self.specs["red"], "--base", base, "--edit", "red",
                                    "--run", "red", "--out", order)
        self.assertEqual(code, 0, self.err)
        (self.repo / "red").write_text("exit 0\n")
        work = f"{self.repo}@{self.commit()}"
        claim = self.save("claim.json", {"charter": "charter/claim/v0", "order": digest,
                                         "result": "done", "changed_paths": ["red"]})
        receipt = self.dir / "plain-receipt.json"
        self.assertEqual(self.charter("check", order, "--digest", digest, "--base", base,
                                      "--candidate", work, "--claim", claim,
                                      "--receipt", receipt)[0], 0, self.err)
        gate = ("gate", "review", order, receipt, "--digest", digest, "--candidate", work)
        self.assertEqual(self.charter(*gate)[0], 0, self.err)
        self.assertIn("not established; checks ran in: local mode", self.err)
        self.sign_by_hand(receipt)
        self.assertEqual(self.charter(*gate, "--signers", self.dir / "signers")[0], 1)
        self.assertIn("a rehearsal", self.err)

    def test_local_receipt_does_not_count_even_if_the_real_key_signs_it(self):
        self.complete("green", self.root)
        for mode in ("local", "none", "vm"):
            with self.subTest(mode):
                commit = self.rehearse("red", self.root, "exit 0\n")
                path = self.folder / "receipt.json"
                receipt = json.loads(path.read_text())
                receipt["isolation"]["mode"] = mode
                path.write_text(json.dumps(receipt))
                self.sign_by_hand(path)
                self.record("red")
                accepted = mode == "vm"
                self.assertEqual(self.status()[1]["red"], "accepted" if accepted else "refused")
                self.assertEqual(self.review("red", commit, *self.options()), 0 if accepted else 1)
                self.assertEqual(self.issue("blend", self.root), 1)
                if not accepted:
                    self.assertIn("a rehearsal", self.err)
                shutil.rmtree(self.evidence / "red")

    def release(self, change=None):
        """Take two stages and the one that needs them to a release. Return the gate's answer."""
        base = self.both()
        if change:
            path = self.evidence / "red/receipt.json"
            path.write_text(json.dumps(change(json.loads(path.read_text()))))
            self.sign_by_hand(path)
        blend = self.complete("blend", base)
        self.assertEqual(self.issue("frame", blend, None, "--release", "explicit"), 0, self.err)
        frame = self.finish("frame", blend, "exit 0\n")
        self.assertEqual(self.code, 0, self.err)
        permit = self.dir / "permit.json"
        self.assertEqual(self.charter("authorize", self.folder / "receipt.json", "--name", "owner",
                                      "--key", self.make_key("owner"), "--out", permit)[0], 0)
        self.assertEqual(self.review("frame", frame, *self.options()), 0, self.err)
        return self.charter(
            "gate", "release", self.folder / "order.json", self.folder / "receipt.json",
            "--digest", self.digest, "--candidate", f"{self.repo}@{frame}", *self.options(),
            "--authorization", permit)[0]

    def complete(self, name, base):
        self.assertEqual(self.issue(name, base), 0, self.err)
        commit = self.finish(name, base, "exit 0\n")
        self.assertEqual(self.code, 0, self.err)
        self.record(name)
        return commit

    def test_signed_sandboxed_stages_can_lead_to_a_release(self):
        self.assertEqual(self.release(), 0, self.err)

    def test_release_needs_the_sandbox_for_every_stage_underneath(self):
        def in_guest(receipt):
            receipt["isolation"]["mode"] = "vm"
            return receipt

        self.assertEqual(self.release(in_guest), 1)
        self.assertIn("red was not checked in the sandbox", self.err)


