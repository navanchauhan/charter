"""A throwaway virtual machine for each check, using a QEMU and Linux kernel already installed.

The guest has no network card, no disk and no shared folder. Files go in with its boot image,
and one result comes out on its serial console.
"""

import json
import os
import platform
import secrets
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from charter.documents import ORACLE, Refused

QEMU = "qemu-system-aarch64"
JUDGE = 1000
BOOT_ALLOWANCE_S = 30
EXPECTED_PROBE = {
    "judge read-oracle": True, "program read-project": True, "program local-tcp": True,
}


def _entry(name: str, mode: int, data: bytes = b"", group: int = 0) -> bytes:
    """One file in the "newc" cpio format that Linux unpacks at boot. Everything is root's."""
    encoded = name.encode() + b"\0"
    fields = (0, mode, 0, group, 1, 0, len(data), 0, 0, 0, 0, len(encoded), 0)
    header = b"070701" + b"".join(b"%08x" % field for field in fields) + encoded
    return header + b"\0" * (-len(header) % 4) + data + b"\0" * (-len(data) % 4)


def _image(init: bytes, settings: dict, folders: dict) -> bytes:
    parts = [
        _entry("init", 0o100755, init),
        _entry("charter", 0o040700),
        _entry("charter/settings.json", 0o100600, json.dumps(settings).encode()),
    ]
    for folder, tree in folders.items():
        # Only the judge's group may enter the oracle.
        group, hidden = (JUDGE, 0o027) if folder == ORACLE else (0, 0)
        made = set()

        def make(path):
            if path not in made:
                made.add(path)
                parts.append(_entry(path, 0o040755 & ~hidden, group=group))

        make(folder)
        for name, (mode, data) in sorted(tree.items()):
            above = name.split("/")[:-1]
            for depth in range(len(above)):
                make("/".join([folder, *above[:depth + 1]]))
            parts.append(_entry(f"{folder}/{name}", 0o100000 | int(mode[-3:], 8) & ~hidden,
                                data, group))
    return b"".join(parts) + _entry("TRAILER!!!", 0)


class Guest:
    def __init__(self, folder: str) -> None:
        if (sys.platform, platform.machine()) != ("darwin", "arm64"):
            raise Refused("vm isolation has only been shown to work on Apple silicon Macs")
        if not shutil.which(QEMU):
            raise Refused(f"vm isolation needs {QEMU}, which is not installed")
        try:
            self.kernel = Path(folder, "kernel").read_bytes()
            self.init = Path(folder, "init").read_bytes()
        except OSError as error:
            raise Refused(f"the guest folder needs a kernel and an init: {error}") from error
        self.probe()

    def _boot(self, settings: dict, folders: dict, timeout_s: int) -> dict | None:
        token = secrets.token_hex(32)
        with tempfile.TemporaryDirectory(prefix="charter-") as scratch:
            for name, data in (("kernel", self.kernel),
                               ("image", _image(self.init, {**settings, "token": token}, folders))):
                Path(scratch, name).write_bytes(data)
            command = [
                QEMU, "-M", "virt", "-accel", "hvf", "-cpu", "host", "-smp", "1", "-m", "1024",
                "-nodefaults", "-no-user-config", "-nic", "none", "-display", "none",
                "-monitor", "none", "-serial", "stdio", "-no-reboot",
                "-kernel", "kernel", "-initrd", "image",
                "-append", "console=ttyAMA0 loglevel=0 panic=-1",
            ]
            environment = {"PATH": os.environ.get("PATH", os.defpath), "HOME": scratch,
                           "TMPDIR": scratch}
            try:
                output = subprocess.run(
                    command, cwd=scratch, env=environment, stdin=subprocess.DEVNULL,
                    capture_output=True, timeout=timeout_s + BOOT_ALLOWANCE_S).stdout
            except subprocess.TimeoutExpired:
                return None
        for line in output.splitlines():
            if line.startswith(b"CHARTER "):
                try:
                    result = json.loads(line.removeprefix(b"CHARTER "))
                except ValueError:
                    continue
                if isinstance(result, dict) and result.get("token") == token:
                    return result
        return None

    def probe(self) -> None:
        sample = {"probe": ("100644", b"synthetic")}
        result = self._boot({"probe": True}, {"work": sample, ORACLE: sample}, 0)
        found = result.get("probe") if result else "it gave no result"
        if found != EXPECTED_PROBE:
            raise Refused(f"the guest did not behave as required: {found}")

    def run(self, argv: list[str], timeout_s: int, folders: dict) -> tuple[str, int, str]:
        """Return how the check ended (exited, timed_out or unavailable), its code and output."""
        for name in folders:
            argv = [argument.replace("{" + name + "}", f"/{name}") for argument in argv]
        result = self._boot({"argv": argv, "timeout_s": timeout_s}, folders, timeout_s)
        if result is None:
            return "unavailable", 0, "the guest gave no result"
        return result["status"], result["code"], result["output"]
