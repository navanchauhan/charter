"""Run slugify.py as a user would and compare what it prints.

The program runs in its own process, so it cannot end this check early or patch it in memory.
"""

import subprocess
import sys

title, expected = sys.argv[1:]
result = subprocess.run(
    [sys.executable, "slugify.py", title], capture_output=True, text=True, timeout=10
)
if result.returncode != 0 or result.stdout != expected + "\n":
    sys.exit(f"title {title!r}: expected {expected!r}, got {result.stdout!r} "
             f"(exit code {result.returncode})")
