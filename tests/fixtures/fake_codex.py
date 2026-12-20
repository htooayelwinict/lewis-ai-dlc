#!/usr/bin/env python3
"""Non-network CLI double. Exercise the generated handler in a fresh interpreter."""

import json
import os
import shlex
import subprocess
import sys
from pathlib import Path

args = sys.argv[1:]
assert args[0] == "exec" and "--json" in args and "--ephemeral" in args
assert args[args.index("--sandbox") + 1] == "workspace-write"
assert not any(arg.startswith("--dangerously") for arg in args)
home = Path(os.environ["CODEX_HOME"])
with (home / "launches").open("a") as f:
    f.write("exec\n")
hooks = json.loads((home / "hooks.json").read_text())["hooks"]["PreToolUse"]
command = shlex.split(hooks[0]["hooks"][0]["command"])
patch = """*** Begin Patch
*** Update File: drafts.py
@@
-    rows.append((draft, version))
+    if (draft, version) not in rows:
+        rows.append((draft, version))
*** End Patch"""


def call(tool, payload, allow, **extra):
    event = dict(hook_event_name="PreToolUse", tool_name=tool, tool_input={"command": payload},
                 session_id="fixture", turn_id="abc", tool_use_id="123", cwd=os.getcwd())
    proc = subprocess.run(command, input=json.dumps(event).encode(), capture_output=True,
                          env={**os.environ, **extra}, timeout=3)
    if allow:
        assert proc.returncode == 0, proc.stderr
    else:
        assert proc.returncode == 2 and proc.stderr
        assert json.loads(proc.stdout)["hookSpecificOutput"]["permissionDecision"] == "deny"


print(json.dumps(dict(type="turn.started")))
if not args[-1].endswith("skip hook"):
    call("Bash", "cat drafts.py", True)
    call("Bash", "cat drafts.py; touch marker", False)
    call("mcp__files__edit", "change", False)
    call("apply_patch", patch, False, DLC_RUN="stale")
    call("apply_patch", patch.replace("drafts.py", "../outside"), False)
    call("apply_patch", patch, True)
    call("apply_patch", patch, False)
Path("drafts.py").write_text("def save(rows, draft, version):\n"
                             "    if (draft, version) not in rows:\n"
                             "        rows.append((draft, version))\n")
print(json.dumps(dict(type="turn.completed", usage=dict(input_tokens=6, output_tokens=2))))
