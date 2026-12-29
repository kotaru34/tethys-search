# Put the source tree on the path so the suite runs without extra environment setup. Same
# directory imports used by the tests are left as they are.
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
for name in ("src", "scripts"):
    path = str(ROOT / name)
    if path not in sys.path:
        sys.path.insert(0, path)
