"""Offline save/reopen trial. Count real task starts independently of CLI responses."""

import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from tests.support import CLI, PY, ROOT

APP = """import sys
from pathlib import Path
draft = Path("draft.txt")
if sys.argv[1] == "save":
    draft.write_text(sys.argv[2])
else:
    print(draft.read_text())
"""

CHECK = r"""import py_compile, subprocess, sys
from pathlib import Path
step, trace = sys.argv[1:]
with Path(trace).open("a") as f:
    f.write(step + "\n")
if step == "build":
    py_compile.compile("draft.py", cfile="dist/draft.pyc", doraise=True)
else:
    app = "draft.py" if step in ("flow", "baseline") else "dist/draft.pyc"
    cases = ["Train leaves at 8"]
    if step == "full":
        cases.extend(["Changed twice", ""])
    for text in cases:
        subprocess.run([sys.executable, app, "save", text], check=True)
        reopened = subprocess.check_output([sys.executable, app, "open"], text=True)
        if reopened != text + "\n":
            sys.exit(10)
"""


def trial(root, existing):
    env = dict(os.environ, DLC_STATE=str(root / "state"))
    repo = root / "source"
    repo.mkdir()
    (repo / "draft.py").write_text(APP)
    (repo / "check.py").write_text(CHECK)
    trace = root / "launches"
    trace.touch()
    plan = root / "plan.json"
    steps = ["baseline" if existing else "flow", "build", "focus", "full"]
    tasks = [dict(id=name, kind=name, argv=[PY, "-B", "check.py", name, str(trace)],
                  inputs=["check.py"] if name == "focus" else ["."], seconds=10) for name in steps]
    tasks[1]["outputs"] = ["dist/draft.pyc"]
    tasks[2]["needs"] = ["build"]
    mode = "existing" if existing else "new"
    plan.write_text(json.dumps(dict(mode=mode, runtime="python-stdlib", tasks=tasks), indent=2))

    def cli(*args):
        return json.loads(subprocess.check_output([*CLI, *args], env=env, cwd=ROOT, timeout=15))

    cli("init")
    cli("plan", "demo/notes", "--repo", repo, "--file", plan)
    result = dict(mode=mode)
    for stage in ("cold", "repeat"):
        previous = len(trace.read_text().splitlines())
        start = time.monotonic()
        reused = 0
        for name in steps:
            reused += cli("task", "demo/notes", name)["cached"]
            if stage == "cold" and name == "baseline":
                (repo / "draft.py").write_text(APP.replace("draft.txt", "note.txt"))
        elapsed = time.monotonic() - start
        launches = trace.read_text().splitlines()[previous:]
        if launches != (steps if stage == "cold" else []):
            raise RuntimeError(f"unexpected launches: {launches}")
        result[stage] = dict(ms=round(1000 * elapsed, 2), executions=launches, reused=reused)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--existing", action="store_true")
    parser.add_argument("--keep", type=Path, metavar="NEW_DIRECTORY")
    args = parser.parse_args()
    if args.keep:
        args.keep.mkdir(mode=0o700)
        trial(args.keep.resolve(), args.existing)
    else:
        with tempfile.TemporaryDirectory() as tmp:
            trial(Path(tmp).resolve(), args.existing)
