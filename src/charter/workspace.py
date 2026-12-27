"""Reading trees and running checks in throwaway copies of them."""

import os
import re
import signal
import stat
import subprocess
import tempfile
from pathlib import Path
from typing import NamedTuple

from charter.documents import Invalid, digest, encode
from charter.isolation import Isolation

# Never compared and never copied into a check's workspace; receipts list any that were found.
IGNORED = {".git", "__pycache__"}

# A check can exit with this code to say that it did not really run.
SKIP_EXIT_CODE = 77
# The shell's codes for a command that was found but not executable, or not found.
UNAVAILABLE_EXIT_CODES = {126, 127}
# sandbox-exec's own code for being unable to start the command.
SANDBOX_FAILED_EXIT_CODE = 71

_COMMIT = re.compile(r"(.+)@([0-9a-f]{40}|[0-9a-f]{64})")

Tree = dict[str, tuple[str, bytes]]


class Source(NamedTuple):
    tree: Tree
    ignored: list[str]
    unsupported: list[str]
    commit: str  # Empty when read from a directory.


def read_source(location: str, allow_unsupported: bool = False) -> Source:
    """Read a directory, or REPOSITORY@COMMIT with a full commit id.

    Every file is read once, so what is compared is exactly what is later checked.
    """
    match = _COMMIT.fullmatch(str(location))
    source = _read_commit(*match.groups()) if match else _read_directory(Path(location))
    if source.unsupported and not allow_unsupported:
        raise Invalid(f"symlinks, submodules and special files are not supported: "
                      f"{', '.join(source.unsupported)}")
    return source


def _git(repository: str, *args, data=b"") -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", repository, *args], input=data, capture_output=True, env={
        "PATH": os.environ.get("PATH", os.defpath),
        # Read exactly the objects named, with no replacements, user settings or downloads.
        "GIT_NO_REPLACE_OBJECTS": "1", "GIT_NO_LAZY_FETCH": "1", "GIT_GRAFT_FILE": os.devnull,
        "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull,
    })


def continues(location, commit: str) -> bool:
    """Whether REPOSITORY@COMMIT has the other commit in its history. A folder has none."""
    match = _COMMIT.fullmatch(str(location))
    if not match:
        return False
    # The commit graph is a cache that could say something other than the commits do.
    return _git(match[1], "-c", "core.commitGraph=false", "merge-base", "--is-ancestor",
                commit, match[2]).returncode == 0


def _read_commit(repository: str, commit: str) -> Source:
    def git(*args, data=b""):
        result = _git(repository, *args, data=data)
        if result.returncode != 0:
            raise Invalid(f"cannot read {repository}@{commit}: "
                          f"{result.stderr.decode(errors='replace').strip()}")
        return result.stdout

    if git("cat-file", "-t", commit).strip() != b"commit":
        raise Invalid(f"{commit} is not a commit")
    entries, ignored, unsupported = [], set(), []
    for line in git("ls-tree", "-r", "-z", "--full-tree", commit).split(b"\0")[:-1]:
        header, name = line.split(b"\t", 1)
        mode, _, object_id = header.decode().split()
        path = os.fsdecode(name)
        parts = path.split("/")
        if skipped := [i for i, part in enumerate(parts) if part in IGNORED]:
            ignored.add("/".join(parts[:skipped[0] + 1]))
        elif mode in ("100644", "100755"):
            entries.append((path, mode, object_id))
        else:
            unsupported.append(path)
    output = git("cat-file", "--batch", data="".join(f"{e[2]}\n" for e in entries).encode())
    tree, position = {}, 0
    for path, mode, object_id in entries:
        end = output.index(b"\n", position)
        found, kind, size = output[position:end].decode().split()
        if (found, kind) != (object_id, "blob"):
            raise Invalid(f"cannot read {path} at {commit}")
        position = end + 1 + int(size) + 1
        tree[path] = (mode, output[end + 1:position - 1])
    return Source(tree, sorted(ignored), unsupported, commit)


def _read_directory(root: Path) -> Source:
    if not root.is_dir():
        raise Invalid(f"{root} is not a directory")
    tree, ignored, unsupported = {}, [], []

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
                unsupported.append(name)

    visit(root)
    return Source(tree, ignored, unsupported, "")


def write_tree(tree: Tree, root: Path) -> None:
    for name, (mode, data) in tree.items():
        target = root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        target.chmod(int(mode[-3:], 8))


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


def _read_ending(ended: str, code: int, timeout_s: int) -> tuple[str, str]:
    if ended == "timed_out":
        return "timed_out", f"no result after {timeout_s}s"
    if ended != "exited":
        return "unavailable", "it could not be run"
    if code in UNAVAILABLE_EXIT_CODES:
        return "unavailable", f"exit code {code}"
    return {0: "passed", SKIP_EXIT_CODE: "skipped"}.get(code, "failed"), f"exit code {code}"


def _run(argv: list[str], timeout_s: int, tree: Tree, isolation: Isolation,
         mounts: dict[str, Tree], building: bool) -> tuple[str, str, str, Source | None]:
    """Run one command in a fresh copy. Return status, detail, output and, if building, its files.

    Mounts are folders beside the copy. A check can write only to HOME and TMPDIR; a build can
    also write to its copy of the project, which is then thrown away, and to CHARTER_OUT.
    """
    folder = tempfile.TemporaryDirectory(prefix="charter-", dir=isolation.scratch_parent)
    with folder as scratch, tempfile.TemporaryFile() as log:
        # Resolved, because the sandbox matches real paths.
        root = Path(scratch).resolve()
        work, home, temp, out = (root / name for name in ("work", "home", "tmp", "out"))
        for directory in (work, home, temp, *([out] if building else [])):
            directory.mkdir()
        write_tree(tree, work)
        environment = {
            "PATH": isolation.search_path(),
            "HOME": str(home),
            "TMPDIR": str(temp),
            "LANG": "C.UTF-8",
        }
        if building:
            environment["CHARTER_OUT"] = str(out)
        for name, mounted in mounts.items():
            (root / name).mkdir()
            write_tree(mounted, root / name)
            argv = [argument.replace("{" + name + "}", str(root / name)) for argument in argv]
        readable = [work, *(root / name for name in mounts)]
        writable = [home, temp, *([work, out] if building else [])]

        if not isolation.find_program(argv[0], work, root, environment["PATH"]):
            return "unavailable", f"could not find or read {Path(argv[0]).name}", "", None
        process = subprocess.Popen(
            isolation.wrap(argv, readable, writable), cwd=work, env=environment,
            start_new_session=True, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
        )
        try:
            code = process.wait(timeout=timeout_s)
        except subprocess.TimeoutExpired:
            status, detail = _read_ending("timed_out", 0, timeout_s)
        else:
            status, detail = _read_ending("exited", code, timeout_s)
            if isolation.mode == "sandbox" and code == SANDBOX_FAILED_EXIT_CODE:
                status = "unavailable"
        finally:
            # Also stops anything the command left running in its process group.
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                pass
            process.wait()
        log.seek(0)
        output = log.read().decode(errors="replace")
        return status, detail, output, _read_directory(out) if building else None


def run_check(check: dict, tree: Tree, isolation: Isolation, mounts: dict[str, Tree]):
    """Return the check's result and its output."""
    if isolation.guest:
        ended, code, output = isolation.guest.run(
            check["argv"], check["timeout_s"], {"work": tree, **mounts})
        status, detail = _read_ending(ended, code, check["timeout_s"])
    else:
        status, detail, output, _ = _run(
            check["argv"], check["timeout_s"], tree, isolation, mounts, building=False)
    return {"id": check["id"], "status": status, "detail": detail}, output


def run_build(build: dict, tree: Tree, isolation: Isolation) -> tuple[dict, str, Tree]:
    """Return the build's result, its output and the files it left in CHARTER_OUT."""
    status, detail, output, made = _run(
        build["argv"], build["timeout_s"], tree, isolation.builder, {}, building=True)
    files = made.tree if made else {}
    if status == "passed" and (not files or made.unsupported):
        status, detail = "failed", "it left no files, or left links, in CHARTER_OUT"
    artifact = tree_digest(files) if status == "passed" else ""
    return {"status": status, "detail": detail, "artifact": artifact}, output, files
