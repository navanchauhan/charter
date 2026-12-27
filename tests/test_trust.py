"""Exact commits, signatures, enforced isolation and release, on synthetic repositories and keys."""

import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from test_charter import EXAMPLE, CharterTest, sha256

SANDBOX_EXEC = "/usr/bin/sandbox-exec"
SOLUTION = EXAMPLE / "solution" / "slugify.py"


def can_sandbox():
    if sys.platform != "darwin":
        return False
    command = [SANDBOX_EXEC, "-p", "(version 1)(allow default)", "/usr/bin/true"]
    return subprocess.run(command, capture_output=True).returncode == 0


needs_sandbox = unittest.skipUnless(can_sandbox(), "no operating-system sandbox available here")


class Commits(CharterTest):
    """The example as a repository, with one commit for the base and one for the work."""

    def setUp(self):
        super().setUp()
        self.repo = self.base
        self.git("init", "-q")
        self.start = self.commit()
        self.base = f"{self.repo}@{self.start}"

    def git(self, *args):
        environment = {
            "PATH": os.environ["PATH"], "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull,
            **{f"GIT_{role}_{field}": value for role in ("AUTHOR", "COMMITTER")
               for field, value in (("NAME", "Example"), ("EMAIL", "example@example.invalid"))}}
        return subprocess.run(["git", "-C", str(self.repo), *args], env=environment, check=True,
                              capture_output=True, text=True).stdout.strip()

    def commit(self):
        self.git("add", "-A")
        self.git("commit", "-q", "--allow-empty", "-m", "Synthetic commit")
        return self.git("rev-parse", "HEAD")

    def submit(self, text=None):
        (self.repo / "slugify.py").write_text(text or SOLUTION.read_text())
        self.done = self.commit()
        self.work = f"{self.repo}@{self.done}"

    def make_key(self, name):
        path = self.dir / f"{name}-key"
        subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", name, "-f", str(path)],
                       check=True, stdin=subprocess.DEVNULL)
        with (self.dir / "signers").open("a") as file:
            file.write(f"{name} {path.with_suffix('.pub').read_text()}")
        return path


class Pins(Commits):
    def test_order_and_receipt_name_exact_commits(self):
        self.assertEqual(self.order(), 0, self.err)
        self.submit()
        self.assertEqual(self.check(), 0, self.err)
        order, receipt = json.loads((self.dir / "order.json").read_text()), self.read_receipt()
        self.assertEqual(order["base_commit"], self.start)
        self.assertEqual((receipt["base_commit"], receipt["candidate_commit"]),
                         (self.start, self.done))
        self.assertEqual(receipt["claim"], sha256(self.dir / "claim.json"))

    def test_another_base_commit_is_refused_even_with_equal_files(self):
        self.assertEqual(self.order(), 0, self.err)
        self.base = f"{self.repo}@{self.commit()}"
        self.submit()
        self.assertEqual(self.check(), 1)
        self.assertIn("pins base commit", self.err)
        self.assertFalse(self.receipt.exists())

    def test_uncommitted_files_and_replaced_objects_are_not_judged(self):
        self.assertEqual(self.order(), 0, self.err)
        self.submit()
        good = self.git("rev-parse", f"{self.done}:slugify.py")
        (self.repo / "slugify.py").write_text("broken")
        (self.repo / "checks/observe.py").write_text("")
        self.git("replace", good, self.git("hash-object", "-w", "slugify.py"))
        self.assertEqual(self.check(), 0, self.err)

    def test_abbreviated_and_unknown_commits_are_refused(self):
        for commit in (self.start[:12], "0" * 40, "HEAD"):
            with self.subTest(commit):
                self.base = f"{self.repo}@{commit}"
                self.assertEqual(self.order(), 2)


@needs_sandbox
class Signatures(Commits):
    ISOLATED = ("--isolation", "sandbox")

    def setUp(self):
        super().setUp()
        self.key = self.make_key("verifier")
        self.signers = ("--signers", self.dir / "signers")
        self.assertEqual(self.order(), 0, self.err)
        self.submit()

    def signature(self):
        return Path(f"{self.receipt}.sig")

    def signed(self, key=None):
        self.signature().unlink(missing_ok=True)
        self.assertEqual(self.check(*self.ISOLATED, "--key", key or self.key), 0, self.err)

    def test_signed_receipt_is_authenticated(self):
        self.signed()
        self.assertEqual(self.gate("review", *self.signers), 0, self.err)
        self.assertIn("signed by: verifier", self.err)

    def test_unsigned_receipt_is_refused_when_a_signature_is_required(self):
        self.assertEqual(self.check(), 0, self.err)
        self.assertEqual(self.gate("review", *self.signers), 1)
        self.assertIn("is not signed", self.err)

    def test_any_change_to_a_signed_receipt_is_refused(self):
        self.signed()
        self.receipt.write_text(self.receipt.read_text() + "\n")
        self.assertEqual(self.gate("review", *self.signers), 1)

    def test_signature_by_an_unknown_key_is_refused(self):
        allowed = (self.dir / "signers").read_text()
        stranger = self.make_key("stranger")
        (self.dir / "signers").write_text(allowed)
        self.signed(stranger)
        self.assertEqual(self.gate("review", *self.signers), 1)

    def test_signature_for_another_kind_of_document_is_refused(self):
        self.signed()
        for namespace, code in (("charter-adoption-v0", 1), ("charter-receipt-v0", 0)):
            with self.subTest(namespace):
                self.signature().unlink()
                subprocess.run(["ssh-keygen", "-Y", "sign", "-q", "-f", str(self.key), "-n",
                                namespace, str(self.receipt)], check=True, capture_output=True)
                self.assertEqual(self.gate("review", *self.signers), code)

    def test_unusable_key_leaves_no_receipt(self):
        self.assertEqual(self.check(*self.ISOLATED, "--key", self.dir / "signers"), 1)
        self.assertFalse(self.receipt.exists())

    def test_receipt_for_an_earlier_commit_does_not_cover_a_later_one(self):
        self.signed()
        self.work = f"{self.repo}@{self.commit()}"
        self.assertEqual(self.gate("review", *self.signers), 1)
        self.assertIn("different work", self.err)

    def test_signed_receipt_from_local_checks_cannot_release(self):
        (self.dir / "order.json").unlink()
        self.assertEqual(self.order("--release", "explicit"), 0, self.err)
        self.assertEqual(self.check(), 0, self.err)
        subprocess.run(["ssh-keygen", "-Y", "sign", "-q", "-f", str(self.key), "-n",
                        "charter-receipt-v0", str(self.receipt)], check=True, capture_output=True)
        self.assertEqual(self.gate("release", *self.signers), 1)
        self.assertIn("sandboxed checks", self.err)


class Replay(Commits):
    def replay(self):
        return self.charter(
            "replay", self.dir / "order.json", "--digest", self.digest, "--base", self.base,
            "--candidate", self.work, "--claim", self.dir / "claim.json",
            "--receipt", self.receipt)[0]

    def setUp(self):
        super().setUp()
        self.assertEqual(self.order(), 0, self.err)
        self.submit()
        self.assertEqual(self.check(), 0, self.err)

    def test_same_inputs_reproduce_the_receipt(self):
        self.assertEqual(self.replay(), 0, self.err)

    def test_receipt_that_does_not_match_a_new_run_is_refused(self):
        self.submit("print('hello')\n")
        receipt = self.read_receipt()
        receipt["candidate_commit"] = self.done
        self.receipt.write_text(json.dumps(receipt))
        self.assertEqual(self.replay(), 1)
        self.assertIn("candidate_tree, checks, verdict", self.err)


FIXTURE = """
import os, socket
path = os.environ["TMPDIR"] + "/fixture"
server, client = socket.socket(socket.AF_UNIX), socket.socket(socket.AF_UNIX)
server.bind(path)
server.listen()
client.connect(path)
server.accept()[0].sendall(b"hello")
assert client.recv(5) == b"hello"
for address in ("127.0.0.1", "0.0.0.0"):
    try:
        socket.socket().bind((address, 0))
    except PermissionError:
        continue
    raise SystemExit("TCP was allowed")
"""

ESCAPES = """
import os, pathlib, socket
def attempt(action):
    try:
        action()
        return True
    except OSError:
        return False
outside, port = {outside!r}, {port}
here = pathlib.Path("checks/observe.py").resolve()
got = {{
    "read outside": attempt(lambda: open(outside).read()),
    "write outside": attempt(lambda: open(outside, "a").write("x")),
    "list home": attempt(lambda: os.listdir({home!r})),
    "change check": attempt(lambda: here.write_text("")),
    "replace checks": attempt(lambda: os.rename("checks", "old")),
    "network": attempt(lambda: socket.create_connection(("127.0.0.1", port), 2)),
}}
print(sorted(name for name, worked in got.items() if worked))
pathlib.Path(os.environ["TMPDIR"], "scratch").write_text("allowed")
raise SystemExit(any(got.values()))
"""


@needs_sandbox
class Sandbox(Commits):
    ISOLATED = ("--isolation", "sandbox")

    def hostile(self, *isolation):
        """Judge work that tries to escape. Its check passes only if every attempt is blocked."""
        with tempfile.TemporaryDirectory() as folder, socket.socket() as server:
            server.bind(("127.0.0.1", 0))
            server.listen()
            secret = Path(folder, "secret")
            secret.write_text("synthetic")
            self.spec["checks"][0]["argv"] = ["python3", "-c", "pass"]
            self.spec["checks"][1]["argv"] = ["python3", "slugify.py", "x"]
            (self.repo / "slugify.py").write_text("raise SystemExit(1)\n")
            self.base = f"{self.repo}@{self.commit()}"
            self.assertEqual(self.order(*isolation), 0, self.err)
            self.submit(ESCAPES.format(outside=str(secret), port=server.getsockname()[1],
                                       home=str(Path.home())))
            return self.check(*isolation), secret.read_text()

    def test_work_cannot_reach_files_checks_or_network(self):
        self.assertEqual(self.hostile(*self.ISOLATED), (0, "synthetic"), self.err)

    def test_the_same_work_escapes_without_the_sandbox(self):
        code, secret = self.hostile()
        self.assertEqual((code, secret), (1, "syntheticx"))
        self.assertIn("'network'", self.err)
        self.assertIn("'read outside'", self.err)

    def test_sandbox_is_refused_when_it_cannot_be_enforced(self):
        # A sandbox cannot be started inside another one, so this stands in for a machine without.
        root = Path(__file__).parent.parent
        result = subprocess.run(
            [SANDBOX_EXEC, "-p", "(version 1)(allow default)", sys.executable, "-m", "charter",
             "probe"], env={**os.environ, "PYTHONPATH": str(root / "src")},
            capture_output=True, text=True)
        self.assertEqual((result.returncode, result.stdout), (1, ""))
        self.assertIn("did not behave as required", result.stderr)

    def test_extra_read_access_cannot_expose_the_key_or_home(self):
        self.assertEqual(self.order(*self.ISOLATED), 0, self.err)
        self.submit()
        key = self.make_key("verifier")
        for folder in (self.dir, Path.home().parent):
            with self.subTest(folder):
                code = self.check(*self.ISOLATED, "--key", key, "--allow-read", folder)
                self.assertEqual(code, 1)
                self.assertIn("would expose", self.err)

    def test_folders_cannot_be_released(self):
        self.base, self.work = self.repo, self.dir / "copy"
        shutil.copytree(self.repo, self.work, ignore=shutil.ignore_patterns(".git"))
        shutil.copy(SOLUTION, self.work / "slugify.py")
        key = self.make_key("verifier")
        self.assertEqual(self.order(*self.ISOLATED, "--release", "explicit"), 0, self.err)
        self.assertEqual(self.check(*self.ISOLATED, "--key", key), 0, self.err)
        self.assertEqual(self.gate("release", "--signers", self.dir / "signers"), 1)
        self.assertIn("exact commits", self.err)

    def test_fixtures_can_use_unix_sockets_in_scratch_folders(self):
        self.spec["checks"][1]["argv"] = ["python3", "slugify.py", "x"]
        (self.repo / "slugify.py").write_text("raise SystemExit(1)\n")
        self.base = f"{self.repo}@{self.commit()}"
        self.spec["checks"][0]["argv"] = ["python3", "-c", "pass"]
        self.assertEqual(self.order(*self.ISOLATED), 0, self.err)
        self.submit(FIXTURE)
        self.assertEqual(self.check(*self.ISOLATED), 0, self.err)

    def test_release_needs_every_condition(self):
        verifier, owner = self.make_key("verifier"), self.make_key("owner")
        signers = ("--signers", self.dir / "signers")
        self.assertEqual(self.order(*self.ISOLATED, "--release", "explicit"), 0, self.err)
        self.submit()
        self.assertEqual(self.check(*self.ISOLATED, "--key", verifier), 0, self.err)

        def authorize(out, name, key, receipt=self.receipt):
            code, _ = self.charter("authorize", receipt, "--name", name, "--key", key,
                                   "--out", self.dir / out)
            self.assertEqual(code, 0, self.err)
            return "--authorization", self.dir / out

        other = self.save("other.json", {**self.read_receipt(), "claim": "sha256:0"})
        good = authorize("good.json", "owner", owner)
        unsigned = self.save("unsigned.json", json.loads(good[1].read_text()))
        refusals = {
            "separate authorization": (),
            "is not signed": ("--authorization", unsigned),
            "same party": authorize("same.json", "verifier", verifier),
            "but 'verifier' signed it": authorize("named.json", "owner", verifier),
            "different receipt": authorize("receipt.json.other", "owner", owner, other),
        }
        for reason, extra in refusals.items():
            with self.subTest(reason):
                self.assertEqual(self.gate("release", *signers, *extra), 1)
                self.assertIn(reason, self.err)
        self.assertEqual(self.gate("release", *good), 1)  # No signers file.
        self.assertEqual(self.gate("release", *signers, *good), 0, self.err)
        self.assertIn("Charter does not perform it.", self.err)
