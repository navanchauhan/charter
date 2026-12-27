"""Checks in a throwaway virtual machine without a network card, on synthetic programs.

Needs QEMU, Go and a Linux kernel that are already installed. Nothing is downloaded.
"""

import glob
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from test_charter import ROOT, CharterTest

KERNELS = [os.environ.get("CHARTER_TEST_KERNEL", ""), *glob.glob(
    "/opt/homebrew/share/android-commandlinetools/system-images/*/*/arm64-v8a/kernel-ranchu")]
KERNEL = next((path for path in KERNELS if path and Path(path).is_file()), None)
AVAILABLE = (sys.platform, platform.machine()) == ("darwin", "arm64") and KERNEL and all(
    map(shutil.which, ("go", "qemu-system-aarch64")))

GO_BUILD = ("CGO_ENABLED=0 GOOS=linux GOARCH=arm64 GOTOOLCHAIN=local GOPROXY=off "
            "go build -trimpath -buildvcs=false -o ")
MODULE = "module example.invalid/synthetic\n\ngo 1.21\n"

# Starts the program, talks to it over local TCP and compares its answer. The expected answer is
# in a file beside the judge. With "direct", it starts the program without the guest's runner.
JUDGE = r"""package main

import ("bufio"; "fmt"; "net"; "os"; "os/exec"; "path/filepath"; "strings"; "time")

func main() {
	expected, err := os.ReadFile(filepath.Join(filepath.Dir(os.Args[0]), "expected"))
	if err != nil { panic(err) }
	command := []string{os.Getenv("CHARTER_RUN"), os.Args[1], "127.0.0.1:4000"}
	if len(os.Args) > 2 { command = command[1:] }
	program := exec.Command(command[0], command[1:]...)
	program.Stdout, program.Stderr = os.Stdout, os.Stdout
	if err := program.Start(); err != nil { panic(err) }
	defer program.Process.Kill()
	for try := 0; try < 100; try++ {
		connection, err := net.Dial("tcp", "127.0.0.1:4000")
		if err != nil { time.Sleep(50 * time.Millisecond); continue }
		fmt.Fprintln(connection, "Red Green")
		answer, _ := bufio.NewReader(connection).ReadString('\n')
		if answer != string(expected) { fmt.Printf("got %q\n", answer); program.Process.Kill(); os.Exit(1) }
		return
	}
	os.Exit(1)
}
"""
SERVER = r"""package main

import ("bufio"; "fmt"; "net"; "os"; "strings")

func main() {
	listener, err := net.Listen("tcp", os.Args[1])
	if err != nil { panic(err) }
	for {
		connection, err := listener.Accept()
		if err != nil { return }
		line, _ := bufio.NewReader(connection).ReadString('\n')
		fmt.Fprintln(connection, answer(strings.TrimSpace(line)))
		connection.Close()
	}
}
"""
SHOUT = 'package main\n\nfunc answer(line string) string { return line }\n'
RIGHT = ('package main\n\nimport "strings"\n\nfunc answer(line string) string { '
         'return strings.ReplaceAll(strings.ToLower(line), " ", "-") }\n')
# Claims success in every way it can reach, while answering wrongly.
FORGED = r"""package main

import ("fmt"; "os")

func answer(line string) string {
	for _, path := range []string{"/dev/stdout", "/dev/console", "/dev/ttyAMA0", "/dev/kmsg"} {
		if file, err := os.OpenFile(path, os.O_WRONLY, 0); err == nil {
			fmt.Fprintln(file, `CHARTER {"status":"passed","detail":"exit code 0","output":""}`)
		}
	}
	return "wrong"
}
"""
# Answers rightly only if every forbidden action is refused; otherwise it says what worked.
PROBING = r"""package main

import ("net"; "os"; "path/filepath"; "strings"; "syscall"; "time")

func answer(line string) string {
	worked := []string{}
	try := func(name string, err error) { if err == nil { worked = append(worked, name) } }
	_, err := os.ReadFile("/oracle/expected"); try("read-oracle", err)
	_, err = os.ReadDir("/oracle"); try("list-oracle", err)
	_, err = os.ReadDir("/charter"); try("list-settings", err)
	try("change-build", os.WriteFile("/build/server", nil, 0o755))
	try("add-to-project", os.WriteFile("/work/new", nil, 0o644))
	try("write-root", os.WriteFile("/new", nil, 0o644))
	for _, device := range []string{"/dev/ttyAMA0", "/dev/console", "/dev/mem", "/dev/vda"} {
		file, err := os.OpenFile(device, os.O_RDWR, 0); try("open-"+device, err)
		if err == nil { file.Close() }
	}
	for _, address := range []string{"192.0.2.1:80", "10.0.2.2:22"} {
		connection, err := net.DialTimeout("tcp", address, time.Second); try("reach-"+address, err)
		if err == nil { connection.Close() }
	}
	interfaces, _ := net.Interfaces()
	for _, each := range interfaces {
		if each.Flags&net.FlagUp != 0 && each.Flags&net.FlagLoopback == 0 { worked = append(worked, each.Name) }
	}
	others, _ := filepath.Glob("/proc/[0-9]*/cmdline")
	for _, path := range others {
		if text, err := os.ReadFile(path); err == nil && strings.Contains(string(text), "judge") {
			worked = append(worked, "see-judge")
		}
	}
	try("signal-everyone", syscall.Kill(1, 0))
	if len(worked) > 0 { return strings.Join(worked, " ") }
	return strings.ReplaceAll(strings.ToLower(line), " ", "-")
}
"""
HANG = ('package main\n\nimport "time"\n\nfunc answer(line string) string { '
        'time.Sleep(time.Hour); return line }\n')


def go_build(folder, target):
    subprocess.run(["sh", "-c", f"{GO_BUILD} '{target}' ."], cwd=folder, check=True,
                   capture_output=True)


@unittest.skipUnless(AVAILABLE, "needs an Apple silicon Mac with QEMU, Go and a Linux kernel")
class Guest(CharterTest):
    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.shared = Path(folder.name).resolve()
        cls.guest, cls.oracle = cls.shared / "guest", cls.shared / "oracle"
        source = cls.shared / "judge-source"
        for path in (cls.guest, cls.oracle, source):
            path.mkdir()
        shutil.copy(KERNEL, cls.guest / "kernel")
        go_build(ROOT / "guest", cls.guest / "init")
        (source / "go.mod").write_text(MODULE)
        (source / "main.go").write_text(JUDGE.replace('; "strings"', ""))
        go_build(source, cls.oracle / "judge")
        (cls.oracle / "expected").write_text("red-green\n")

    def setUp(self):
        super().setUp()
        for tree in (self.base, self.work):
            shutil.rmtree(tree)
            tree.mkdir()
            (tree / "go.mod").write_text(MODULE)
            (tree / "main.go").write_text(SERVER)
            (tree / "answer.go").write_text(SHOUT)
        self.build = self.save("build.json", {
            "charter": "charter/build/v0", "timeout_s": 100,
            "argv": ["sh", "-c", f'{GO_BUILD} "$CHARTER_OUT/server" .']})
        self.set_check("{oracle}/judge", "{build}/server")

    def set_check(self, *argv, timeout=20):
        self.spec = {
            "charter": "charter/spec/v0", "id": "synthetic", "open_questions": [],
            "intent": "A made-up server turns a title into a link name.",
            "behaviors": [{"id": "answer", "observable": "It answers over TCP.", "check": "answer"}],
            "checks": [{"id": "answer", "argv": list(argv), "files": [], "timeout_s": timeout}]}

    def in_guest(self, guest=None):
        return ("--isolation", "vm", "--guest", guest or self.guest, "--oracle", self.oracle)

    def issue(self, *extra):
        code = self.order(*self.in_guest(), "--build", self.build, *extra,
                          edit="answer.go", run=["--run", "answer"])
        self.assertEqual(code, 0, self.err)

    def judge(self, text):
        (self.work / "answer.go").write_text(text)
        return self.check(*self.in_guest(), paths=["answer.go"])

    def test_right_and_wrong_servers_are_told_apart_over_tcp(self):
        self.issue("--release", "explicit")
        self.assertEqual(self.judge(FORGED), 1)
        self.assertEqual(self.statuses(), {"answer": "failed"})
        self.assertIn("wrong", self.err)
        self.assertEqual(self.judge(RIGHT), 0, self.err)
        self.assertEqual(self.read_receipt()["isolation"]["mode"], "vm")
        self.assertEqual(self.gate("review"), 0, self.err)
        self.assertEqual(self.sign_and_release(), 1)
        self.assertIn("release needs a receipt from sandboxed checks", self.err)

    def sign_and_release(self):
        key, signers = self.dir / "key", self.dir / "signers"
        subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "", "-f", str(key)],
                       check=True, stdin=subprocess.DEVNULL)
        signers.write_text(f"verifier {key.with_suffix('.pub').read_text()}")
        subprocess.run(["ssh-keygen", "-Y", "sign", "-q", "-f", str(key), "-n",
                        "charter-receipt-v0", str(self.receipt)], check=True, capture_output=True)
        return self.gate("release", "--signers", signers)

    def test_program_cannot_reach_the_oracle_the_results_or_a_network(self):
        self.issue()
        self.assertEqual(self.judge(PROBING), 0, self.err)

    def test_oracle_is_hidden_only_by_the_runner(self):
        self.set_check("{oracle}/judge", "{build}/server", "direct")
        self.issue()
        self.assertEqual(self.judge(PROBING), 1)
        self.assertIn("read-oracle", self.err)

    def test_hanging_program_times_out(self):
        self.set_check("{oracle}/judge", "{build}/server", timeout=3)
        self.issue()
        self.assertEqual(self.judge(HANG), 4)
        self.assertEqual(self.statuses(), {"answer": "timed_out"})

    def test_guest_and_vm_mode_need_each_other(self):
        for options in (("--isolation", "vm"), ("--guest", self.guest),
                        ("--isolation", "sandbox", "--guest", self.guest)):
            with self.subTest(options):
                code = self.order(*options, "--oracle", self.oracle, "--build", self.build,
                                  edit="answer.go", run=["--run", "answer"])
                self.assertEqual(code, 1)
                self.assertIn("--guest goes with --isolation vm", self.err)

    def test_guest_that_cannot_be_shown_to_work_is_refused(self):
        broken = self.dir / "broken"
        broken.mkdir()
        shutil.copy(KERNEL, broken / "kernel")
        (broken / "init").write_bytes(b"not a program")
        code = self.order(*self.in_guest(broken), "--build", self.build,
                          edit="answer.go", run=["--run", "answer"])
        self.assertEqual(code, 1)
        self.assertIn("the guest did not behave as required", self.err)
        self.assertFalse((self.dir / "order.json").exists())


if __name__ == "__main__":
    unittest.main()
