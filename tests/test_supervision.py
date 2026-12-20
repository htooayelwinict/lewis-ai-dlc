import json
import os
import signal
import subprocess
import time
from pathlib import Path

from dlc.lease import held
from tests.support import CHANGE, CLI, FIX, PAIR, PY, ROOT, Sandbox, wait_for

STOP_SIGNALS = (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)


def event(n):
    return json.dumps({"type": "turn.completed", "usage": {"input_tokens": n,
                       "cached_input_tokens": n // 2, "output_tokens": 1}})


class Supervision(Sandbox):
    def test_no_coding_tokens_for_diagnostics_or_missing_executable(self):
        initial = self.register("--tokens", "100")
        self.assertEqual(self.cli("status", *PAIR)["tokens_left"], 100)
        diag = self.cli(*self.args("diagnose", initial, "--why", "check baseline"), rc=3)
        self.assertEqual((diag["phase"], diag["tokens_left"]), ("ready", 100))
        self.assertLess(diag["wall_ms_left"], initial["wall_ms_left"])
        missing = self.edit(diag, command=[self.tmp / "missing-editor"])
        self.assertLess(missing["wall_ms_left"], diag["wall_ms_left"])
        self.assertEqual((missing["phase"], missing["tokens_left"], missing["incident"]["tokens"]),
                         ("paused", 100, 0))
        self.assertEqual(missing["failures"], 0)
        self.assertEqual(diag["diagnostic"]["tokens"], 0)

    def test_permission_and_format_errors_are_confirmed_nonlaunches(self):
        editor = self.tmp / "editor"
        editor.write_text("not an executable format\n")
        for mode in (0o600, 0o700):
            with self.subTest(mode=oct(mode)):
                editor.chmod(mode)
                pair = (PAIR[0], f"mode-{mode}")
                initial = self.register("--tokens", "100", pair=pair)
                state = self.edit(initial, command=[editor], pair=pair)
                self.assertEqual((state["phase"], state["tokens_left"]), ("paused", 100))
                self.assertLess(state["wall_ms_left"], initial["wall_ms_left"])

    def test_launched_noop_requires_metering_and_charges_reported_usage(self):
        initial = self.register("--tokens", "100")
        paused = self.edit(initial, "noop", command=[PY, "-c", f"print({event(7)!r})"])
        self.assertEqual((paused["phase"], paused["tokens_left"]), ("paused", 92))
        ready = self.cli(*self.args("reconcile", paused, "--evidence", "no changes", actor="owner"))
        unknown = self.edit(ready, "noop", why="try another input")
        self.assertEqual(self.marker.read_text(), "noop\n")
        self.assertEqual((unknown["phase"], unknown["tokens_left"]), ("terminal", 0))

    def metered(self, status, report, mode="good", **opts):
        code = f"import runpy,sys; sys.argv=['change',{mode!r}]; runpy.run_path({str(FIX/'change.py')!r}); print({report!r})"
        return self.edit(status, mode, command=[PY, "-c", code], **opts)

    def test_token_limit_across_handoff(self):
        initial = self.register("--tokens", "10")
        first = self.metered(initial, event(6), "bad")
        self.assertEqual(first["tokens_left"], 3)
        ready = self.fresh(first)
        self.assertEqual(ready["tokens_left"], 3)
        second = self.metered(ready, event(3))
        self.assertEqual(second["phase"], "terminal")
        self.assertIn("token budget", second["reason"])
        self.assertEqual(second["tokens_left"], 0)
        self.edit(second, rc=2)
        self.assertFalse(self.marker.exists())

    def test_meter_exact_and_missing_invalid_duplicate(self):
        initial = self.register("--tokens", "10")
        good = self.metered(initial, event(9), rc=0)
        self.assertEqual(good["tokens_left"], 0)
        for i, report in enumerate(('{"type":"turn.started"}', "junk", event(-1),
                                    event(2) + "\n" + event(2))):
            with self.subTest(report=report):
                pair = (PAIR[0], f"meter-{i}")
                reg = self.register("--tokens", "10", pair=pair)
                result = self.metered(reg, report, pair=pair)
                self.assertEqual(result["phase"], "terminal")
                self.assertEqual(result["failures"], 0)
                self.assertEqual(result["tokens_left"], 0)

    def test_usage_stops_live_command(self):
        reg = self.register("--tokens", "2", "--seconds", "10")
        code = f"import time; print({event(9)!r},flush=True); time.sleep(8)"
        result = self.edit(reg, command=[PY, "-c", code])
        self.assertIn("token budget", result["reason"])
        self.assertLess(result["incident"]["elapsed_ms"], 5000)
        self.assertEqual(result["incident"]["tokens"], 10)

    def test_editor_worktree_has_no_enclosing_ledger_or_git_metadata(self):
        initial = self.register()
        code = ("import pathlib,sys; cwd=pathlib.Path.cwd(); "
                "pathlib.Path(sys.argv[1]).write_text(str(cwd)); "
                "assert not (cwd.parent/'metadata').exists()")
        noop = self.edit(initial, command=[PY, "-c", code, self.marker])
        self.assertEqual(noop["incident"]["exit"], 0)
        work = Path(self.marker.read_text())
        self.assertTrue(work.is_relative_to(self.tmp))
        self.assertFalse(work.is_relative_to(self.state))
        self.assertFalse(work.is_relative_to(self.repo))
        self.assertFalse(work.exists())

    def test_rejected_requests_leave_no_attempt_directories(self):
        first = self.edit(self.register())
        before = set(self.state.iterdir())
        self.edit(first, "swap", rc=2)
        self.assertEqual(set(self.state.iterdir()), before)

    def test_evidence_frozen_and_active_repo_untouched(self):
        check = self.tmp / "fixed.py"
        check.write_bytes((FIX / "original.py").read_bytes())
        reg = self.register("--original", check)
        check.write_text("raise SystemExit(0)")
        (self.repo / "drafts.py").write_text("pending local edit")
        (self.repo / "keep").write_text("private")
        index = self.git("write-tree")
        failed = self.edit(reg)
        self.assertEqual(failed["last_result"]["checks"]["original"], "fail")
        self.assertEqual(self.git("write-tree"), index)
        self.assertEqual((self.repo / "drafts.py").read_text(), "pending local edit")
        self.assertEqual((self.repo / "keep").read_text(), "private")
        self.assertEqual(self.git("rev-parse", "HEAD"), self.base)
        self.assertEqual(self.git("worktree", "list", "--porcelain").count("worktree "), 1)
        evidence = self.state / failed["last_result"]["id"]
        self.assertTrue((evidence / "candidate.diff").is_file())
        self.assertIn("schedule", (evidence / "original.out").read_text())
        self.assertEqual(self.invoke("export", *PAIR, "--expect", failed["version"]).stdout, b"")

    def test_failed_command_and_failed_check_do_not_pass(self):
        reg = self.register()
        cmd = [PY, "-c", "open('drafts.py','w').write('valid = 1'); raise SystemExit(7)"]
        failed = self.edit(reg, command=cmd)
        self.assertEqual(failed["phase"], "terminal")
        self.assertEqual(failed["failures"], 0)
        self.assertIn("exited 7", failed["reason"])
        pair = (PAIR[0], "crash")
        reg = self.register(pair=pair)
        cmd = [PY, "-c", "open('drafts.py','w').write('bad syntax')"]
        error = self.edit(reg, pair=pair, command=cmd)
        self.assertEqual(error["phase"], "terminal")
        self.assertEqual(error["failures"], 0)
        self.assertIn("check original", error["reason"])

    def test_bad_baseline_and_check_mutation(self):
        self.register("--original", FIX / "preserve.py", rc=2)
        broken = self.tmp / "broken.py"
        broken.write_text("raise SystemExit(1)")
        self.register("--original", broken, rc=2)
        self.cli("status", *PAIR, rc=2)
        broken.write_text((FIX / "original.py").read_text().replace(
            "print(rows)", "if len(rows) == 1: open('artifact', 'w').close()"))
        reg = self.register("--original", broken)
        failed = self.edit(reg, "good")
        self.assertIn("modified", failed["reason"])
        self.assertEqual(failed["phase"], "terminal")

    def test_wall_time_includes_fixed_checks(self):
        check = self.tmp / "slow.py"
        check.write_text((FIX / "original.py").read_text().replace(
            "print(rows)", "if len(rows) == 1: import time; time.sleep(5)"))
        reg = self.register("--seconds", "4", "--wall", "0.8", "--original", check)
        failed = self.edit(reg, "good")
        self.assertEqual(failed["phase"], "terminal")
        self.assertIn("wall time", failed["reason"])
        self.assertEqual(failed["wall_ms_left"], 0)
        self.assertEqual(failed["failures"], 0)

    def sleeper(self):
        child = ("from pathlib import Path; import time; time.sleep(1.5); "
                 f"Path({str(self.tmp / 'escaped')!r}).touch()")
        code = ("import subprocess, sys, time; from pathlib import Path; "
                f"proc=subprocess.Popen([sys.executable, '-c', {child!r}]); "
                f"Path({str(self.marker)!r}).write_text(str(proc.pid)); time.sleep(10)")
        return [PY, "-c", code]

    def test_timeout_scoped_process_group(self):
        reg = self.register("--seconds", "0.8")
        bystander = subprocess.Popen([PY, "-c", "import time; time.sleep(10)"])
        try:
            failed = self.edit(reg, command=self.sleeper())
            self.assertTrue(self.marker.exists())
            self.assertIn("wall time", failed["reason"])
            self.assertEqual(failed["phase"], "terminal")
            time.sleep(1)
            self.assertFalse((self.tmp / "escaped").exists())
            self.assertIsNone(bystander.poll())
        finally:
            bystander.terminate()
            bystander.wait()

    def test_supervisor_death_before_spawn_returns_cannot_orphan_editor(self):
        # Stop the real supervisor at the exact point where the OS has launched
        # the editor but Popen has yet to hand the child back to the caller.
        editor = """import fcntl, os, time
fd = os.open('lease', os.O_CREAT | os.O_WRONLY, 0o600)
fcntl.flock(fd, fcntl.LOCK_EX)
os.write(fd, b'editor running')
time.sleep(4)
"""
        supervisor = """import os, signal, subprocess, sys, time
from pathlib import Path
from dlc.process import execute
from tests.support import wait_for
root = Path(sys.argv[1])
spawn = subprocess.Popen
def die_during_start(*args, **kwargs):
    child = spawn(*args, **kwargs)
    wait_for(root / 'lease')
    os.kill(os.getpid(), signal.SIGKILL)
subprocess.Popen = die_during_start
execute([sys.executable, '-c', sys.argv[2]], root, os.environ, time.monotonic()+10, root, 'test', {})
"""
        proc = subprocess.run([PY, "-B", "-c", supervisor, self.tmp, editor],
                              cwd=ROOT, env=self.env, start_new_session=True, timeout=8)
        self.assertEqual(proc.returncode, -signal.SIGKILL)
        self.assertTrue((self.tmp / "lease").read_bytes())
        deadline = time.monotonic() + 1
        while held(self.tmp) and time.monotonic() < deadline:
            time.sleep(0.01)
        self.assertFalse(held(self.tmp), "editor still running after supervisor died during startup")

    def test_unarmed_watcher_times_out_before_editor_launch(self):
        initial = self.register("--tokens", "100")
        args = self.args("run", initial, "--why", "exercise delayed startup",
                         "--", *CHANGE, "good", self.marker)
        slow = ("import os, sys, time; from dlc.__main__ import main; "
                "os.setpgid = lambda *_: time.sleep(10); sys.exit(main(sys.argv[1:]))")
        proc = subprocess.run([PY, "-B", "-c", slow, *args], cwd=ROOT, env=self.env,
                              capture_output=True, timeout=4, start_new_session=True)
        self.assertEqual(proc.returncode, 1, proc.stderr)
        self.assertFalse(self.marker.exists())
        paused = json.loads(proc.stdout)
        self.assertEqual((paused["phase"], paused["tokens_left"]), ("paused", 100))

    def check_interruption(self, status, sig, initial):
        incident = status["incident"]
        expected = "KeyboardInterrupt" if sig == signal.SIGINT else f"supervisor received signal {int(sig)}"
        self.assertIn(expected, incident["error"])
        self.assertEqual(status["failures"], 0)
        self.assertLess(status["wall_ms_left"], initial["wall_ms_left"])
        self.assertFalse(held(self.state / incident["id"]))

    def interrupted_launch(self, stage, sig, capped):
        pair = (PAIR[0], f"{stage}-{sig.name.lower()}-{int(capped)}")
        initial = self.register(*(["--tokens", "100"] if capped else []), pair=pair)
        args = self.args("run", initial, "--why", "interrupt editor launch",
                         "--", *CHANGE, "good", self.marker, pair=pair)
        supervisor = """import os, signal, socket, subprocess, sys, time
from dlc.__main__ import main
stage, sig = sys.argv[1:3]
signal.signal(signal.SIGINT, signal.default_int_handler)
def interrupt():
    os.kill(os.getpid(), int(sig))
if stage == "watcher":
    # The child cannot arm. Signal the supervisor exactly at its readiness wait.
    os.setpgid = lambda *_: time.sleep(5)
    socket.socket.recv = lambda *_: interrupt()
else:
    spawn = subprocess.Popen
    def interrupt_editor(*args, **kwargs):
        if "process_group" in kwargs:
            interrupt()
        return spawn(*args, **kwargs)
    subprocess.Popen = interrupt_editor
sys.exit(main(sys.argv[3:]))
"""
        proc = subprocess.run([PY, "-B", "-c", supervisor, stage, str(int(sig)), *args],
                              cwd=ROOT, env=self.env, capture_output=True, timeout=4,
                              start_new_session=True)
        self.assertEqual(proc.returncode, 1, proc.stderr)
        self.assertFalse(self.marker.exists())
        status = json.loads(proc.stdout)
        self.check_interruption(status, sig, initial)
        return status

    def test_interrupt_during_watcher_setup_preserves_usage(self):
        for sig in STOP_SIGNALS:
            for capped in (True, False):
                with self.subTest(signal=sig, capped=capped):
                    status = self.interrupted_launch("watcher", sig, capped)
                    self.assertEqual((status["phase"], status["tokens_left"], status["incident"]["tokens"]),
                                     ("paused", 100 if capped else None, 0))
                    self.assertTrue(status["incident"]["unchanged"])

    def test_interrupt_at_editor_popen_keeps_usage_unknown(self):
        for sig in STOP_SIGNALS:
            for capped in (True, False):
                with self.subTest(signal=sig, capped=capped):
                    status = self.interrupted_launch("editor", sig, capped)
                    self.assertEqual((status["phase"], status["tokens_left"], status["incident"]["tokens"]),
                                     ("terminal", 0 if capped else None, None))
                    self.assertFalse(status["incident"].get("unchanged"))

    def test_running_editor_stops_promptly_with_unknown_usage(self):
        for sig in STOP_SIGNALS:
            with self.subTest(signal=sig):
                pair = (PAIR[0], f"running-{sig.name.lower()}")
                marker = self.tmp / sig.name
                initial = self.register("--tokens", "100", "--seconds", "4", pair=pair)
                args = self.args("run", initial, "--why", "interrupt running editor",
                                 "--", *CHANGE, "wait", marker, self.tmp / "release", pair=pair)
                with subprocess.Popen([*CLI, *args], cwd=ROOT, env=self.env, start_new_session=True,
                                      stdout=subprocess.PIPE, stderr=subprocess.PIPE) as proc:
                    wait_for(marker)
                    start = time.monotonic()
                    proc.send_signal(sig)
                    out, err = proc.communicate(timeout=6)
                self.assertEqual(proc.returncode, 1, err)
                status = json.loads(out)
                self.check_interruption(status, sig, initial)
                self.assertLess(time.monotonic() - start, 2)
                self.assertEqual((status["phase"], status["tokens_left"], status["incident"]["tokens"]),
                                 ("terminal", 0, None))

    def test_orphan_lease_and_explicit_reconciliation(self):
        reg = self.register("--seconds", "10")
        argv = self.args("run", reg, "--why", "simulate lost terminal", "--", *self.sleeper())
        with subprocess.Popen([*CLI, *argv], cwd=ROOT, env=self.env) as proc:
            wait_for(self.marker)
            active = self.cli("status", *PAIR)
            os.kill(proc.pid, signal.SIGKILL)
            proc.wait(timeout=3)
        directory = self.state / active["active"]["id"]
        deadline = time.monotonic() + 3
        while held(directory) and time.monotonic() < deadline:
            time.sleep(0.01)
        self.edit(active, "bad", rc=2)
        end = self.cli(*self.args("reconcile", active, "--evidence", "confirmed group stopped",
                                  actor="owner"))
        self.assertEqual(end["phase"], "terminal")
        self.assertEqual(end["failures"], 0)
        self.assertLessEqual(end["wall_ms_left"], reg["wall_ms_left"] - 10000)
        self.edit(end, "good", rc=2)
        time.sleep(1.6)
        self.assertFalse((self.tmp / "escaped").exists())
