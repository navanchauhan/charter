# Lending log

A made-up program, used to test rebuilding from intent and spec alone. All names and data are invented.

- `project/` is the original: intent, behavior, public examples, withheld checks and a Python program.
- `rebuilds/` holds a Perl and a JavaScript version.

Each rebuild was written by a separate AI agent with a fresh context. It was given only the exported package, and told not to look elsewhere or use the network. Those limits were instructions, not enforced.
The package's tree digest was `sha256:546c67851ccd1982145fce78e023830630cef630eb5267c171c677477f5f1297`.

Both passed the withheld checks the first time.
Both also pointed out that the behavior for invalid UTF-8 was easy to miss. The original crashed on it. It was fixed, and a withheld case was added after both rebuilds were finished. They passed that too, unchanged.
