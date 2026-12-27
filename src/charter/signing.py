"""Signatures by OpenSSH's ssh-keygen. Charter never creates, stores or prints a key."""

import os
import subprocess
import tempfile
from pathlib import Path

from charter.documents import Refused


def _ssh_keygen(*args, data: bytes) -> bytes:
    environment = {"PATH": os.environ.get("PATH", os.defpath), "SSH_ASKPASS_REQUIRE": "never"}
    try:
        result = subprocess.run(
            ["ssh-keygen", "-Y", *map(str, args)], input=data, capture_output=True,
            env=environment, start_new_session=True,
        )
    except OSError as error:
        raise Refused(f"ssh-keygen is unavailable: {error.strerror}") from error
    if result.returncode != 0:
        raise Refused(f"ssh-keygen -Y {args[0]} failed")
    return result.stdout


def _namespace(kind: str) -> str:
    # The document's format is part of what is signed, so one kind cannot stand in for another.
    return kind.replace("/", "-")


def sign(data: bytes, key: str, kind: str) -> bytes:
    if not Path(key).is_file():
        raise Refused(f"no signing key at {key}")
    return _ssh_keygen("sign", "-q", "-f", key, "-n", _namespace(kind), data=data)


def signer(path, kind: str, signers: str) -> str:
    """Return who signed the file, according to an ssh allowed-signers file."""
    signature = Path(f"{path}.sig")
    if not signature.is_file():
        raise Refused(f"{path} is not signed")
    # Verify against a private copy, so both steps see the same signature.
    with tempfile.NamedTemporaryFile() as copy:
        copy.write(signature.read_bytes())
        copy.flush()
        found = _ssh_keygen("find-principals", "-s", copy.name, "-f", signers, data=b"")
        principal = found.decode().split("\n")[0]
        _ssh_keygen("verify", "-f", signers, "-I", principal, "-n", _namespace(kind),
                    "-s", copy.name, data=Path(path).read_bytes())
    return principal
