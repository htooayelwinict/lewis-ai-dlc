"""One deterministic editor invocation. Only the tests use the optional markers."""

import os
import sys
import time
from pathlib import Path

mode = sys.argv[1]
if len(sys.argv) > 2:
    with Path(sys.argv[2]).open("a") as marker:
        marker.write(mode + "\n")
if mode == "wait":
    while not Path(sys.argv[3]).exists():
        time.sleep(0.01)
    mode = "bad"
if mode == "noop":
    sys.exit()
assert not Path(".git").exists()
assert "DLC_STATE" not in os.environ
assert "GIT_DIR" not in os.environ
source = Path("drafts.py")
body = {
    "good": "    if (draft, version) not in rows:\n        rows.append((draft, version))\n",
    "swap": "    if not rows:\n        rows.append((draft, version))\n",
    "bad": "    rows.extend([(draft, version)])\n",
}
source.write_text("def save(rows, draft, version):\n" + body[mode])
