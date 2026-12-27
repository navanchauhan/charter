"""Published data contracts that a project's source may repeat word for word.

Only table and index definitions qualify. They say what stored data looks like, not what the
program does with it. SQLite itself decides what they are, so nothing here guesses.
"""

import re
import sqlite3

from charter import documents as docs
from charter import workspace
from charter.documents import Refused

# Text in quotes comes first, so that "--" inside it is not taken for a comment.
_TOKEN = re.compile(
    r"""(?P<quoted>'(?:[^']|'')*'|"(?:[^"]|"")*"|`(?:[^`]|``)*`|\[[^\]]*\])"""
    r"|(?P<comment>--[^\n]*|/\*.*?(?:\*/|\Z))", re.DOTALL)

_ALLOWED = {sqlite3.SQLITE_CREATE_TABLE, sqlite3.SQLITE_CREATE_INDEX, sqlite3.SQLITE_REINDEX,
            sqlite3.SQLITE_READ, sqlite3.SQLITE_FUNCTION}
# How SQLite records a new table. Rows of any other table are not part of a contract.
_RECORDING = {sqlite3.SQLITE_INSERT, sqlite3.SQLITE_UPDATE}


def _without_comments(text: str, path: str) -> str:
    def replace(match):
        if match["comment"] is not None:
            return " "
        if len(match["quoted"].splitlines()) > 1:
            raise Refused(f"shared contract {path}: quoted text may not span lines")
        return match["quoted"]

    return _TOKEN.sub(replace, text)


def _require_definitions(text: str, path: str) -> None:
    def authorize(action, first, *_):
        known = action in _ALLOWED or action in _RECORDING and first == "sqlite_master"
        return sqlite3.SQLITE_OK if known else sqlite3.SQLITE_DENY

    problem = "it defines no table"
    connection = sqlite3.connect(":memory:")
    try:
        connection.set_authorizer(authorize)
        connection.executescript(text)
        connection.set_authorizer(None)
        if connection.execute("SELECT 1 FROM sqlite_master WHERE type = 'table'").fetchone():
            return
    except (sqlite3.Error, ValueError) as error:
        problem = str(error)
    finally:
        connection.close()
    raise Refused(f"shared contract {path} may only hold table and index definitions "
                  f"that SQLite accepts: {problem}")


def read(declared: list, given: workspace.Tree) -> list[bytes]:
    """Return the text of each shared contract, without its comments."""
    texts = []
    for item in declared:
        path = item["file"]
        if path not in given:
            raise Refused(f"shared contract {path} is not a given file")
        data = given[path][1]
        if docs.digest(data) != item["digest"]:
            raise Refused(f"shared contract {path} does not have the digest in the plan: "
                          f"it is {docs.digest(data)}")
        try:
            text = _without_comments(data.decode(), path)
        except UnicodeDecodeError as error:
            raise Refused(f"shared contract {path} is not text") from error
        _require_definitions(text, path)
        texts.append(text.encode())
    return texts
