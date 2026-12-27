"""Looking for likely project details in text that is meant to suit any project."""

import re

from charter.documents import Invalid

SECTIONS = (
    "Objective", "Trigger", "Portable invariants", "Allowed work", "Acceptance evidence",
    "Negative evidence", "Escalation", "Receipt", "Adoption inputs",
)
NUMBER_WORDS = (
    "two three four five six seven eight nine ten eleven twelve fifteen twenty thirty forty fifty "
    "sixty seventy eighty ninety dozen hundred thousand million billion percent twice thrice"
).split()

# In order, so that a link is not also reported as a path.
PATTERNS = (
    ("link or address", r"\w+://\S+|\S+@\S+"),
    ("path", r"\S*[/\\~]\S*|\b\w+\.[a-z]\w*"),
    ("code or identifier",
     r"`[^`]*`|\b\w*_\w+|\b[a-z]+[A-Z]\w*|\b[A-Z][a-z]+[A-Z]\w*|\b[A-Z]{2,}\b"),
    ("number", rf"\S*\d\S*|\b(?i:{'|'.join(NUMBER_WORDS)})\b"),
    # A capital after a lowercase word or a comma, so not at the start of a sentence or cell.
    ("name", r"(?<=[a-z,;] )(?!I\b)[A-Z][\w-]*"),
)


def find(text: str, denied: list[str]) -> list[tuple[int, str, str]]:
    """Return the line, kind and text of everything that looks specific to a project."""
    phrases = [r"\s+".join(map(re.escape, entry.split())) for entry in denied]
    patterns = [("denied word", rf"(?i)(?<!\w)(?:{'|'.join(phrases)})(?!\w)")] if phrases else []
    found = []
    for number, line in enumerate(text.splitlines(), 1):
        if re.fullmatch(r"[|\s:-]*", line):
            continue
        for kind, pattern in [*patterns, *PATTERNS]:
            for match in re.finditer(pattern, line):
                found.append((number, kind, match[0]))
            line = re.sub(pattern, lambda match: " " * len(match[0]), line)
    return found


def find_gaps(text: str) -> list[str]:
    """Return what a standing requirement is missing."""
    parts = re.split(r"(?m)^## (.+)$", text)
    sections = dict(zip(parts[1::2], parts[2::2]))
    problems = []
    for name in SECTIONS:
        if name not in sections:
            problems.append(f"missing section: {name}")
        elif not re.search(r"\w", sections[name]):
            problems.append(f"empty section: {name}")
    rows = [line for line in sections.get("Adoption inputs", "").splitlines()
            if line.startswith("|")][2:]
    if not rows:
        problems.append("no adoption inputs")
    problems += [f"input is not unset: {row}" for row in rows
                 if not re.fullmatch(r"\| [^|]+ \| Unset \|", row)]
    return problems


def read_denied(text: str) -> list[str]:
    denied = [line.strip() for line in text.splitlines() if line.strip()]
    if not denied:
        raise Invalid("the list of denied words is empty")
    return denied
