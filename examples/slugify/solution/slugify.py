import re
import sys

print("-".join(re.findall(r"[a-z0-9]+", sys.argv[1].lower())))
