"""Local paired measurements. No credentials, network or model."""

import argparse
import json
import math
import os
import platform
import statistics
import subprocess
import tempfile
import time
from collections import defaultdict
from pathlib import Path

from . import fixture
from .support import CHANGE, CLI, FIX, PY, ROOT


def benchmark(tmp, samples):
    state, repo, direct = tmp / "state", tmp / "repo", tmp / "direct"
    fixture.create(repo)
    direct.mkdir()
    env = dict(HOME=str(tmp), PATH=os.environ["PATH"], LANG="C")
    control = dict(env, DLC_STATE=str(state))
    times = defaultdict(list)

    def call(cmd, cwd=ROOT, env=control, data=None, code=0):
        proc = subprocess.run(cmd, cwd=cwd, env=env, input=data, capture_output=True, timeout=15)
        if proc.returncode != code:
            raise RuntimeError((cmd, proc.returncode, proc.stdout, proc.stderr))
        return proc.stdout

    def measure(name, *args, **kwargs):
        start = time.perf_counter_ns()
        result = call(*args, **kwargs)
        times[name].append((time.perf_counter_ns() - start) / 1e6)
        return result

    call([*CLI, "init"])
    config = json.loads(call([*CLI, "hook-config"]))
    handler = config["hooks"]["PreToolUse"][0]["hooks"][0]["command"]
    checks = [[PY, "-I", "-B", "-c", (FIX / path).read_text()]
              for path in ("original.py", "preserve.py")]

    for i in range(samples):
        pair = ("demo/notes", f"save-{i}")
        call([*CLI, "register", *pair, "--repo", repo, "--owner", "owner", "--reviewer", "peer",
              "--original", FIX / "original.py", "--preserve", f"edits={FIX / 'preserve.py'}"])
        version = json.loads(measure("status", [*CLI, "status", *pair]))["version"]
        hook_env = dict(env, DLC_PROJECT=pair[0], DLC_BEHAVIOR=pair[1])
        for name, command, rc in [("hook_allow", "cat drafts.py", 0), ("hook_deny", "touch x", 2)]:
            event = dict(hook_event_name="PreToolUse", tool_name="Bash", cwd=str(repo),
                         tool_input=dict(command=command))
            measure(name, ["/bin/sh", "-c", handler], repo, hook_env, json.dumps(event).encode(), rc)

        (direct / "drafts.py").write_bytes((FIX / "drafts.py").read_bytes())
        start = time.perf_counter_ns()
        measure("editor", [*CHANGE, "good"], direct, env)
        measure("original", checks[0], direct, env)
        measure("preserved", checks[1], direct, env)
        times["direct"].append((time.perf_counter_ns() - start) / 1e6)
        result = measure("supervised", [*CLI, "run", *pair, "--expect", version, "--by", "editor",
                                       "--why", "identify by version", "--", *CHANGE, "good"])
        if json.loads(result)["phase"] != "verified":
            raise RuntimeError("unexpected verdict")
        times["overhead"].append(times["supervised"][-1] - times["direct"][-1])

    return {"samples": samples, "python": platform.python_version(), "machine": platform.machine(),
            "ms": {k: dict(p50=round(statistics.median(v), 2),
                           p95=round(sorted(v)[math.ceil(.95 * len(v)) - 1], 2))
                   for k, v in times.items()}}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--samples", type=int, default=30)
    args = parser.parse_args()
    if args.samples < 1:
        parser.error("supply a positive sample count")
    with tempfile.TemporaryDirectory() as directory:
        print(json.dumps(benchmark(Path(directory).resolve(), args.samples), indent=2))
