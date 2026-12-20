import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

from . import fixture

ROOT = Path(__file__).resolve().parents[1]
FIX = fixture.FIX
PY = sys.executable
CLI = [PY, "-B", "-m", "dlc"]
CHANGE = [PY, "-B", str(FIX / "change.py")]
PAIR = ("demo/notes", "save-once")


def wait_for(path):
    deadline = time.monotonic() + 5
    while not path.exists() or not path.stat().st_size:
        if time.monotonic() > deadline:
            raise AssertionError(f"missing marker {path}")
        time.sleep(0.01)


class Sandbox(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name).resolve()
        self.repo = self.tmp / "repo"
        self.marker = self.tmp / "marker"
        self.state = self.tmp / "state"
        self.env = dict(PATH=os.environ["PATH"], HOME=str(self.tmp), TMPDIR=str(self.tmp),
                        DLC_STATE=str(self.state),
                        GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull, LANG="C")
        self.base = fixture.create(self.repo)
        self.cli("init")

    def git(self, *argv, data=None):
        return fixture.git(self.repo, *argv, data=data)

    def revision(self, title="fixture", parent=None):
        return fixture.revision(self.repo, title, parent)

    def invoke(self, *argv, stdin=None):
        return subprocess.run([*CLI, *argv], env=self.env, cwd=ROOT, capture_output=True,
                              input=stdin, timeout=10)

    def cli(self, *argv, rc=0):
        proc = self.invoke(*argv)
        self.assertEqual(proc.returncode, rc, (argv, proc.stdout, proc.stderr))
        return json.loads(proc.stdout)

    def register(self, *extra, pair=PAIR, rc=0):
        return self.cli("register", *pair, "--repo", self.repo, "--owner", "owner", "--reviewer",
                        "peer", "--original", FIX / "original.py",
                        "--preserve", f"edits={FIX / 'preserve.py'}", *extra, rc=rc)

    def args(self, action, status, *extra, actor="editor", pair=PAIR):
        return [action, *pair, "--expect", status["version"], "--by", actor, *extra]

    def edit(self, status, mode="bad", *, actor="editor", rc=1, pair=PAIR, command=None, why=None):
        return self.cli(*self.args("run", status, "--why", why or mode, "--",
                                   *(command or [*CHANGE, mode, self.marker]), actor=actor, pair=pair),
                        rc=rc)

    def fresh(self, failed, pair=PAIR):
        diagnosis = self.cli(*self.args("diagnose", failed, "--why", "reproduce on base", pair=pair),
                             rc=3)
        self.assertEqual(diagnosis["phase"], "evidence_required")
        trace = self.tmp / "trace"
        trace.write_text("two separate requests shared the delay window")
        return self.cli(*self.args("evidence", diagnosis, "--challenge", "time cannot identify edits",
                                   "--trace", trace, pair=pair))
