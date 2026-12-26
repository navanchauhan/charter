"""Reading trees and running checks in throwaway copies of them."""

import os
import signal
import stat
import subprocess
import tempfile
from pathlib import Path

from charter.documents import Invalid, digest, encode

# Never compared and never copied into a check's workspace; receipts list any that were found.
IGNORED = {".git", "__pycache__"}

ISOLATION = (
    "Fresh temporary copy per check, pinned files taken from the base, environment reduced to "
    "PATH, HOME, TMPDIR and LANG. Not an operating-system sandbox: network and filesystem "
    "access are not restricted."
)

# A check can exit with this code to say that it did not really run.
SKIP_EXIT_CODE = 77

Tree = dict[str, tuple[str, bytes]]


def read_tree(root) -> tuple[Tree, list[str]]:
    """Read every file once, so what is compared is exactly what is later checked."""
    root = Path(root)
    if not root.is_dir():
        raise Invalid(f"{root} is not a directory")
    tree, ignored = {}, []

    def visit(directory: Path):
        for path in sorted(directory.iterdir()):
            name = path.relative_to(root).as_posix()
            mode = path.lstat().st_mode
            if path.name in IGNORED:
                ignored.append(name)
            elif stat.S_ISDIR(mode):
                visit(path)
            elif stat.S_ISREG(mode):
                executable = "100755" if mode & stat.S_IXUSR else "100644"
                tree[name] = (executable, path.read_bytes())
            else:
                raise Invalid(f"{name} is a symlink or special file, which v0 does not support")

    visit(root)
    return tree, ignored


def manifest(tree: Tree) -> dict[str, str]:
    return {path: f"{mode} {digest(data)}" for path, (mode, data) in tree.items()}


def tree_digest(tree: Tree) -> str:
    return digest(encode(manifest(tree)))


def changes(base: Tree, candidate: Tree) -> dict[str, str]:
    result = {}
    for path in sorted(base.keys() | candidate.keys()):
        if path not in base:
            result[path] = "added"
        elif path not in candidate:
            result[path] = "removed"
        elif base[path] != candidate[path]:
            result[path] = "modified"
    return result


def run_check(check: dict, tree: Tree) -> tuple[dict, str]:
    """Run one check in a fresh copy of the tree. Return its result and its output."""
    with tempfile.TemporaryDirectory(prefix="charter-") as scratch, tempfile.TemporaryFile() as log:
        work, home, temp = (Path(scratch, name) for name in ("work", "home", "tmp"))
        for directory in (work, home, temp):
            directory.mkdir()
        for name, (mode, data) in tree.items():
            target = work / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
            target.chmod(int(mode[-3:], 8))
        environment = {
            "PATH": os.environ.get("PATH", os.defpath),
            "HOME": str(home),
            "TMPDIR": str(temp),
            "LANG": "C.UTF-8",
        }

        try:
            process = subprocess.Popen(
                check["argv"], cwd=work, env=environment, start_new_session=True,
                stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
            )
        except OSError as error:
            status, detail = "unavailable", f"could not start {check['argv'][0]}: {error.strerror}"
        else:
            try:
                code = process.wait(timeout=check["timeout_s"])
            except subprocess.TimeoutExpired:
                status, detail = "timed_out", f"no result after {check['timeout_s']}s"
            else:
                status = {0: "passed", SKIP_EXIT_CODE: "skipped"}.get(code, "failed")
                detail = f"exit code {code}"
            finally:
                # Also stops anything the check left running in its process group.
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except (ProcessLookupError, PermissionError):
                    pass
                process.wait()
        log.seek(0)
        output = log.read().decode(errors="replace")
    return {"id": check["id"], "status": status, "detail": detail}, output
