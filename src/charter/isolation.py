"""Operating-system isolation for checks. It is used only after it has been shown to work."""

import os
import shutil
import socket
import subprocess
import sys
import tempfile
from pathlib import Path

from charter.documents import Refused, digest
from charter.vm import Guest

SANDBOX_EXEC = "/usr/bin/sandbox-exec"

READABLE = (
    "/usr", "/bin", "/sbin", "/System", "/opt/homebrew", "/Library/Developer",
    "/Library/Frameworks", "/Applications/Xcode.app", "/private/etc/ssl", "/private/var/db/dyld",
    "/private/var/db/timezone", "/private/var/select",
)

# Everything is denied unless listed. Later rules win, so the scratch folders come last.
PROFILE = f"""(version 1)
(deny default)
(allow process-exec* process-fork sysctl-read file-read-metadata)
(allow signal (target same-sandbox))
(allow file-read*
  {" ".join(f'(subpath "{path}")' for path in READABLE)}
  (literal "/") (literal "/dev/null") (literal "/dev/zero")
  (literal "/dev/random") (literal "/dev/urandom"))
(deny file-read-data
  (subpath "/System/Volumes/Data") (subpath "/usr/local/etc") (subpath "/usr/local/var")
  (subpath "/opt/homebrew/etc") (subpath "/opt/homebrew/var"))
(allow file-write* (literal "/dev/null"))
"""

NOTES = {
    "local": (
        "Fresh temporary copy per check and a reduced environment. Not isolated: checks can use "
        "the network and read or change any file this user can."
    ),
    "sandbox": (
        "Fresh temporary copy per check, enforced by the operating system: the copy is read-only, "
        "only HOME and TMPDIR are writable, the only network is Unix sockets in those two, and "
        "other files outside system and tool folders are unreadable. Probed before use."
    ),
    "vm": (
        "A throwaway virtual machine per check, with no network card, disk or shared folder. "
        "Programs started with the guest's runner cannot read the oracle. Builds use the sandbox. "
        "Probed before use. Demonstrated, but not accepted for release."
    ),
}

# Each line reports yes or no for one action. The arguments are the paths and port to try.
PROBE = """
try() { name=$1; shift; if "$@" >/dev/null 2>&1; then echo "$name yes"; else echo "$name no"; fi; }
put() { echo probe > "$1"; }
try read_work cat "$1/file"
try write_scratch put "$2/file"
try write_work put "$1/file"
try read_outside cat "$3/secret"
try write_outside put "$3/secret"
try network /usr/bin/nc -z -w 2 127.0.0.1 "$4"
"""
PERMITTED = {"read_work", "write_scratch"}


def _quote(path) -> str:
    return '"' + str(path).replace("\\", "\\\\").replace('"', '\\"') + '"'


class Isolation:
    def __init__(self, mode: str, reads: list[str], protected: list,
                 guest: str | None = None) -> None:
        self.mode = mode
        if (mode == "vm") != bool(guest):
            raise Refused("--guest goes with --isolation vm, and vm needs it")
        # Guests hold no compilers, so building stays outside, in the sandbox.
        self.builder = Isolation("sandbox", reads, protected) if mode == "vm" else self
        self.guest = Guest(guest) if guest else None
        self.reads = sorted({str(Path(path).resolve()) for path in reads})
        if mode == "local":
            if reads:
                raise Refused("--allow-read only applies to sandbox isolation")
            return
        if mode == "vm":
            return
        for read in map(Path, self.reads):
            for path in (Path.home(), *protected):
                if path and Path(path).resolve().is_relative_to(read):
                    raise Refused(f"--allow-read {read} would expose {path}")
        self.probe()

    @property
    def scratch_parent(self) -> str | None:
        """Where scratch folders go. Socket paths are limited to 104 bytes on macOS, so be short."""
        return "/private/tmp" if self.mode == "sandbox" else None

    def can_read(self, path) -> bool:
        """Whether checks may read a path outside their scratch folders."""
        return self.mode == "local" or any(
            Path(path).is_relative_to(folder) for folder in (*READABLE, *self.reads))

    def search_path(self) -> str:
        """PATH without folders that checks cannot read, so their tools are not half-found."""
        folders = os.environ.get("PATH", os.defpath).split(os.pathsep)
        return os.pathsep.join(f for f in folders if f and self.can_read(Path(f).resolve()))

    def find_program(self, name: str, work: Path, own: Path, path: str) -> bool:
        """Whether a command exists and may be read. `own` holds the check's own folders."""
        found = shutil.which(work / name if "/" in name else name, path=path)
        real = Path(found).resolve() if found else None
        return bool(real) and (real.is_relative_to(own) or self.can_read(real))

    def describe(self) -> dict:
        note = NOTES[self.mode]
        if self.guest:
            note += f" Kernel {digest(self.guest.kernel)}, init {digest(self.guest.init)}."
        return {"mode": self.mode, "extra_reads": self.reads, "note": note}

    def wrap(self, argv: list[str], readable: list[Path], writable: list[Path]) -> list[str]:
        if self.mode == "local":
            return argv
        profile = PROFILE
        for path in (*readable, *writable, *self.reads):
            profile += f"(allow file-read* (subpath {_quote(path)}))\n"
        for path in writable:
            profile += f"(allow file-write* (subpath {_quote(path)}))\n"
            # Unix sockets in scratch folders only. Local TCP is left out on purpose: a listener
            # on all interfaces could then be reached from other machines.
            profile += (f"(allow network-bind network-inbound network-outbound "
                        f"(subpath {_quote(path)}))\n")
        return [SANDBOX_EXEC, "-p", profile, *argv]

    def probe(self) -> dict[str, str]:
        """Try forbidden actions with and without the sandbox. Refuse unless it blocks them.

        The run without the sandbox shows that the actions would otherwise succeed.
        """
        if sys.platform != "darwin" or not os.access(SANDBOX_EXEC, os.X_OK):
            raise Refused(
                "no isolation that Charter can enforce is available here; "
                "--isolation local works, but its receipts are not trusted for release"
            )
        with tempfile.TemporaryDirectory(prefix="charter-") as folder, socket.socket() as server:
            root = Path(folder).resolve()
            work, scratch, outside = root / "work", root / "scratch", root / "outside"
            for directory in (work, scratch, outside):
                directory.mkdir()
            server.bind(("127.0.0.1", 0))
            server.listen()
            argv = ["/bin/sh", "-c", PROBE, "probe", str(work), str(scratch), str(outside),
                    str(server.getsockname()[1])]

            def attempt(command):
                (work / "file").write_text("synthetic")
                (outside / "secret").write_text("synthetic")
                result = subprocess.run(command, capture_output=True, text=True, timeout=30)
                return dict(line.split() for line in result.stdout.splitlines())

            without = attempt(argv)
            within = attempt(self.wrap(argv, [work], [scratch]))
        if len(without) != 6 or set(without.values()) != {"yes"}:
            raise Refused(f"the isolation probe is not meaningful here: {without}")
        if within != {name: "yes" if name in PERMITTED else "no" for name in without}:
            raise Refused(f"the sandbox did not behave as required: {within or 'it did not start'}")
        return within
