"""Run with python3 -B -m unittest -v tests.test_process on either checkout."""

import os
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from dlc.ledger import Refused
from dlc.process import clean_env, execute, watched_group


class GroupCleanup(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)

    def run_editor(self, code):
        return execute([sys.executable, "-B", "-c", code], self.root, clean_env(self.root),
                       time.monotonic() + 3, self.root, "editor", {})

    def test_one_supervisor_shutdown(self):
        # Observe the real syscall, including any native errors on a repeated kill.
        calls = []
        killpg = os.killpg

        def observe(pgid, sig):
            calls.append((pgid, sig))
            return killpg(pgid, sig)

        with patch.object(os, "killpg", observe):
            self.assertEqual(self.run_editor("import os; print(os.getpgrp())"), 0)
        pgid = int((self.root / "editor.out").read_bytes())
        self.assertNotEqual(pgid, os.getpgrp())
        self.assertEqual(calls, [(pgid, signal.SIGKILL)])

    def test_drain_output_when_descendant_holds_both_pipes(self):
        code = """import os, sys, time
if os.fork() == 0:
    time.sleep(8)
    os._exit(0)
sys.stdout.buffer.write(b'a' * 131073)
sys.stderr.buffer.write(b'b' * 131073)
"""
        self.assertEqual(self.run_editor(code), 0)
        self.assertEqual((self.root / "editor.out").read_bytes(), b"a" * 131073)
        self.assertEqual((self.root / "editor.err").read_bytes(), b"b" * 131073)

    def test_watcher_already_stopped_group_at_deadline(self):
        with patch.object(os, "killpg", wraps=os.killpg) as signals:
            with watched_group(time.monotonic() + 0.3) as pgid:
                # Hold the supervisor until its independent watcher has acted.
                end = time.monotonic() + 2
                while not os.waitid(os.P_PID, pgid, os.WEXITED | os.WNOHANG | os.WNOWAIT):
                    self.assertLess(time.monotonic(), end)
                    time.sleep(0.005)
        signals.assert_not_called()  # Only the forked watcher signalled this group.
        with self.assertRaises(ChildProcessError):
            os.waitpid(pgid, os.WNOHANG)

    def test_lost_watcher_cannot_leave_editor_or_descendant_alive(self):
        helpers = []
        fork = os.fork
        spawn = subprocess.Popen

        def observe_fork():
            pid = fork()
            if pid:
                helpers.append(pid)
            return pid

        def lose_watcher(*args, **kwargs):
            editor = spawn(*args, **kwargs)
            for role in ("editor", "descendant"):
                while not (self.root / role).exists():
                    self.assertLess(time.monotonic(), deadline)
                    time.sleep(0.002)
            # The original watcher was also the leader. If separate, kill
            # only the watcher and leave the leader and editor group intact.
            pgid = kwargs["process_group"]
            watcher = next((pid for pid in helpers if pid != pgid), helpers[0])
            os.kill(watcher, signal.SIGKILL)
            return editor

        code = """import os, sys, time
from pathlib import Path
role = "editor" if os.fork() else "descendant"
Path(role).touch()
time.sleep(max(0, float(sys.argv[1]) - time.monotonic()))
Path(role + ".escaped").touch()
"""
        deadline = time.monotonic() + 0.4
        with (patch.object(os, "fork", observe_fork),
              patch.object(subprocess, "Popen", lose_watcher),
              self.assertRaisesRegex(Refused, "wall time exceeded")):
            execute([sys.executable, "-B", "-c", code, str(deadline + 0.25)],
                    self.root, clean_env(self.root), deadline, self.root, "timeout", {})
        time.sleep(max(0, deadline + 0.5 - time.monotonic()))
        self.assertEqual(list(self.root.glob("*.escaped")), [])
        for pid in helpers:
            with self.assertRaises(ChildProcessError):
                os.waitpid(pid, os.WNOHANG)

    def test_permission_denial_reaches_supervisor(self):
        supervisor = os.getpid()
        killpg = os.killpg
        denied = []

        def deny(pgid, sig):
            if os.getpid() == supervisor:
                denied.append(pgid)
                raise PermissionError("group shutdown denied")
            return killpg(pgid, sig)

        with patch.object(os, "killpg", deny), self.assertRaisesRegex(PermissionError, "shutdown denied"):
            self.run_editor("pass")
        self.assertEqual(len(denied), 1)
        with self.assertRaises(ChildProcessError):
            os.waitpid(denied[0], os.WNOHANG)

    def test_watcher_permission_denial_survives_supervisor_fallback(self):
        supervisor = os.getpid()
        killpg = os.killpg
        stopped = []

        def deny_watcher(pgid, sig):
            if os.getpid() not in (supervisor, pgid):
                raise PermissionError("watcher denied")
            killpg(pgid, sig)
            stopped.append(pgid)

        with patch.object(os, "killpg", deny_watcher), self.assertRaises(PermissionError):
            with watched_group(time.monotonic() + 0.3) as pgid:
                time.sleep(0.4)
        self.assertEqual(stopped, [pgid])
