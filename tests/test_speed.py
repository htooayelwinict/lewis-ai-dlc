import json
import signal
import subprocess
import time

from tests.support import CLI, PAIR, PY, ROOT, Sandbox, wait_for


PROJECT = PAIR[0]


class SpeedFixture(Sandbox):
    def setUp(self):
        super().setUp()
        self.plan = self.tmp / "trusted.json"
        self.log = self.tmp / "launches"
        self.question = self.tmp / "evidence.json"
        self.question.write_text(json.dumps(dict(question="Was the lock transient?",
                                                 observation="The fixture lock was released.")))
        self.source = self.repo / "src"
        self.source.mkdir()
        (self.source / "value").write_text("hello")
        (self.repo / "config").write_text("debug")
        (self.repo / "tool.py").write_text("""import sys, time
from pathlib import Path
name, log, action = sys.argv[1:]
with Path(log).open("a") as f:
    f.write(name + "\\n")
if action == "wait":
    while not Path(log + ".release").exists():
        time.sleep(0.01)
if action == "fail" or (action == "flaky" and not Path(log + ".release").exists()):
    sys.exit(10)
if action == "build" or (name == "pack" and action == "wait"):
    Path("out").mkdir()
    Path("out/result").write_text(Path("src/value").read_text() + Path("config").read_text())
if action == "check":
    assert Path("out/result").read_text().endswith("debug")
""")
        self.spec = dict(mode="new", runtime="stdlib-v1", tasks=[
            self.task("start", "flow"),
            self.task("pack", "build", "build", inputs=["tool.py", "src", "config"],
                      outputs=["out/result"]),
            self.task("check", "focus", "check", needs=["pack"]),
            self.task("lint", "focus", inputs=["tool.py", "drafts.py"]),
            self.task("suite", "full", inputs=["."]),
        ])

    def task(self, name, kind, action="ok", **options):
        return dict(id=name, kind=kind, argv=[PY, "-B", "tool.py", name, str(self.log), action],
                    seconds=options.pop("seconds", 4), inputs=options.pop("inputs", ["tool.py"]), **options)

    def pin(self, *args, rc=0):
        self.plan.write_text(json.dumps(self.spec))
        return self.cli("plan", PROJECT, "--repo", self.repo, "--file", self.plan, *args, rc=rc)

    def run_task(self, name, *args, rc=0):
        return self.cli("task", PROJECT, name, *args, rc=rc)

    def next_work(self):
        return self.cli("next", PROJECT)


class Speed(SpeedFixture):
    def test_flow_first_then_one_full_check_and_warm_handoff(self):
        self.pin()
        self.assertEqual(self.next_work()["next"], ["start"])
        self.run_task("pack", rc=2)
        self.assertFalse(self.log.exists())
        self.run_task("start")
        self.run_task("pack")
        self.run_task("check")
        self.run_task("suite", rc=2)
        self.run_task("lint")
        self.run_task("suite")
        self.plan.write_text("{}")
        for task in self.spec["tasks"]:
            self.assertTrue(self.run_task(task["id"])["cached"])
        self.assertEqual(self.log.read_text().splitlines(), ["start", "pack", "check", "lint", "suite"])
        self.assertFalse((self.repo / "out").exists())
        self.assertEqual(self.next_work()["next"], [])
        self.assertTrue(self.next_work()["complete"])
        self.run_task("suite", "--fresh", self.question, rc=2)
        self.run_task("lint", "--fresh", self.question)
        self.assertTrue(self.run_task("suite")["cached"])

    def test_success_requires_freshly_produced_nonempty_build_outputs(self):
        self.spec["tasks"][1] = self.task("pack", "build", inputs=["."], outputs=["out/result"])
        (self.repo / "out").mkdir()
        old = self.repo / "out/result"
        old.write_text("leftover")
        self.pin()
        self.run_task("start")
        self.run_task("pack", rc=2)
        old.unlink()
        self.run_task("pack", rc=1)
        self.run_task("check", rc=2)
        self.assertEqual(self.log.read_text().splitlines(), ["start", "pack"])

    def test_speed_evidence_never_changes_repair_history_or_approval(self):
        before = self.register("--tokens", "100")
        self.pin()
        for name in ("start", "pack", "check", "lint", "suite"):
            self.run_task(name)
        self.assertEqual(self.cli("status", *PAIR), before)
        self.cli("gate", *PAIR, "--expect", before["version"], "--head", self.base,
                 "--base", self.base, rc=2)

    def test_existing_requires_pinned_baseline_before_changes(self):
        self.spec["mode"] = "existing"
        self.spec["tasks"][0] = self.task("before", "baseline", "fail", expect=10,
                                          inputs=["tool.py", "src"])
        self.pin()
        value = self.source / "value"
        value.write_text("too early")
        self.run_task("before", rc=2)
        self.run_task("pack", rc=2)
        value.write_text("hello")
        self.run_task("before")
        value.write_text("candidate")
        self.assertTrue(self.run_task("before")["cached"])
        self.run_task("pack")
        self.assertEqual(self.log.read_text().splitlines(), ["before", "pack"])

    def test_existing_baseline_survives_source_rename_and_focus_revision(self):
        original = self.repo / "original.txt"
        original.write_text("before")
        self.spec["mode"] = "existing"
        self.spec["tasks"][0] = self.task("before", "baseline", inputs=["tool.py", "original.txt"])
        version = self.pin()["plan"]
        before = self.run_task("before")
        original.rename(self.repo / "renamed.txt")
        self.spec["tasks"][3]["seconds"] = 12
        self.pin("--expect", version)
        self.assertEqual(self.run_task("before")["id"], before["id"])
        self.run_task("lint")
        self.assertEqual(self.log.read_text().splitlines(), ["before", "lint"])

    def test_existing_plan_revision_never_repins_edited_source_as_original(self):
        self.spec["mode"] = "existing"
        self.spec["tasks"][0] = self.task("before", "baseline", inputs=["tool.py", "src"])
        version = self.pin()["plan"]
        before = self.run_task("before")
        (self.source / "value").write_text("edited")
        self.spec["tasks"][0]["seconds"] = 15
        self.pin("--expect", version, rc=2)
        self.spec["tasks"][0]["seconds"] = 4
        self.spec["runtime"] = "changed"
        self.pin("--expect", version, rc=2)
        self.assertEqual(self.next_work()["plan"], version)
        self.assertEqual(self.run_task("before")["id"], before["id"])
        self.assertEqual(self.log.read_text(), "before\n")

    def test_artifact_loss_dirty_files_and_dependencies(self):
        self.pin()
        for name in ("start", "pack", "check", "lint", "suite"):
            result = self.run_task(name)
            if name == "pack":
                output = self.state / result["id"] / "files/out/result"
        self.assertEqual(output.read_text(), "hellodebug")
        output.write_text("wrong")
        self.run_task("check", rc=2)
        self.run_task("suite", rc=2)
        self.assertFalse(self.run_task("pack")["cached"])
        # A verified rebuild with identical bytes restores the original inputs.
        self.assertTrue(self.run_task("check")["cached"])
        (self.repo / "drafts.py").write_text("dirty tracked input")
        self.assertTrue(self.run_task("pack")["cached"])
        self.run_task("suite", rc=2)
        self.assertFalse(self.run_task("lint")["cached"])
        (self.source / ".ignored").write_text("extra")
        self.run_task("check", rc=2)
        self.assertFalse(self.run_task("pack")["cached"])
        self.assertFalse(self.run_task("check")["cached"])
        (self.repo / "config").unlink()
        self.run_task("pack", rc=2)
        self.run_task("check", rc=2)

    def test_plan_validation_and_pinned_command_changes(self):
        check = self.spec["tasks"][2]
        for invalid in (dict(needs=["missing"]), dict(inputs=["../state"]), dict(argv="false"),
                        dict(argv=["sh", "-c", "true"]), dict(seconds=0), dict(extra="typo")):
            self.spec["tasks"][2] = dict(check, **invalid)
            self.pin(rc=2)
        self.spec["tasks"][2] = check
        version = self.pin()["plan"]
        self.run_task("start")
        self.spec["tasks"][0]["argv"][-1] = "other"
        self.pin(rc=2)
        updated = self.pin("--expect", version)
        self.pin("--expect", version, rc=2)
        self.assertFalse(self.run_task("start")["cached"])
        self.spec["runtime"] = "stdlib-v2"
        self.pin("--expect", updated["plan"])
        self.assertFalse(self.run_task("start")["cached"])

    def test_unrelated_gate_change_preserves_build_and_failure_budget(self):
        readme = self.repo / "README.md"
        readme.write_text("first")
        self.spec["tasks"][0]["inputs"].append("README.md")
        self.spec["tasks"][3]["argv"][-1] = "fail"
        version = self.pin()["plan"]
        self.run_task("start")
        built = self.run_task("pack")
        failed = self.run_task("lint", rc=1)
        readme.write_text("unrelated")
        self.run_task("pack", rc=2)
        self.run_task("start")
        self.assertEqual(self.run_task("pack")["id"], built["id"])
        self.assertEqual(self.run_task("lint", rc=2)["id"], failed["id"])
        readme.write_text("first")
        self.spec["tasks"][3]["inputs"].reverse()
        self.pin("--expect", version)
        self.assertEqual(self.run_task("lint", rc=2)["id"], failed["id"])
        self.assertEqual(self.log.read_text().splitlines().count("lint"), 1)

    def test_root_and_explicit_children_preserve_failed_task_identity(self):
        (self.source / "empty").mkdir()
        lint = self.spec["tasks"][3]
        lint["inputs"] = ["."]
        lint["argv"][-1] = "fail"
        version = self.pin()["plan"]
        self.run_task("start")
        failed = self.run_task("lint", rc=1)
        expected = ("failed", failed["id"], failed["key"])
        for inputs in (["config", "drafts.py", "src", "tool.py"],
                       ["config", "drafts.py", "src/empty", "src/value", "tool.py"],
                       [".", "src/value"]):
            with self.subTest(inputs=inputs):
                lint["inputs"] = inputs
                version = self.pin("--expect", version)["plan"]
                board = self.next_work()
                state = board["tasks"]["lint"]
                self.assertEqual((state["status"], state.get("id"), state["key"]), expected)
                self.assertNotIn("lint", board["next"])
                retry = self.run_task("lint", rc=2)
                self.assertEqual((retry["status"], retry["id"], retry["key"]), expected)
        self.assertEqual(self.log.read_text().splitlines(), ["start", "lint"])

    def test_inventory_keeps_only_staged_children_and_their_parents(self):
        from dlc.ledger import digest
        from dlc.tasks import sources
        nested = self.source / "nest"
        nested.mkdir()
        (nested / "empty").mkdir()
        script = nested / "script"
        script.write_bytes(b"run")
        script.chmod(0o755)
        value = self.source / "value"
        value.chmod(0o600)
        expected = {"nest": None, "nest/empty": None, "nest/script": [0o755, digest(b"run")],
                    "value": [0o600, digest(b"hello")]}
        for inputs in (["."], ["nest", "value"], ["nest/empty", "nest/script", "value"]):
            self.assertEqual(sources(self.source, inputs, {}, time.monotonic() + 2), expected)
        self.assertEqual(sources(nested / "empty", ["."], {}, time.monotonic() + 2), {})

    def test_equivalent_revisions_and_new_labels_cannot_restore_a_retry(self):
        lint = self.spec["tasks"][3]
        lint["argv"][-1] = "fail"
        version = self.pin()["plan"]
        self.run_task("start")
        failed = self.run_task("lint", rc=1)
        self.run_task("lint", "--fresh", self.question, rc=1)
        lint["inputs"].reverse()
        lint["seconds"] = 9
        version = self.pin("--expect", version)["plan"]
        self.assertEqual(self.run_task("lint", rc=2)["key"], failed["key"])
        self.run_task("lint", "--fresh", self.question, rc=2)
        lint["id"] = "renamed"
        self.pin("--expect", version, rc=2)
        lint["id"] = "lint"
        self.spec["tasks"].insert(-1, dict(lint, id="duplicate"))
        self.pin("--expect", version, rc=2)
        self.spec["tasks"].pop(-2)
        self.spec["tasks"][2] = dict(lint, id="check")
        self.pin("--expect", version, rc=2)

    def test_build_output_order_and_directory_conflict(self):
        (self.repo / "out").write_text("regular file")
        self.spec["tasks"][1]["inputs"].append("out")
        self.pin()
        self.run_task("start")
        response = self.run_task("pack", rc=2)
        self.assertIn("out", response["reason"])
        self.assertEqual(self.log.read_text(), "start\n")

    def test_output_order_is_not_a_new_candidate(self):
        tool = self.repo / "tool.py"
        tool.write_text(tool.read_text() + '\nif name == "pack": Path("out/copy").write_text("x")\n')
        outputs = self.spec["tasks"][1]["outputs"]
        outputs.append("out/copy")
        version = self.pin()["plan"]
        self.run_task("start")
        built = self.run_task("pack")
        outputs.reverse()
        self.pin("--expect", version)
        self.assertEqual(self.run_task("pack")["id"], built["id"])

    def test_same_contract_cannot_move_to_another_existing_id(self):
        version = self.pin()["plan"]
        self.run_task("start")
        self.run_task("lint")
        check, lint = self.spec["tasks"][2:4]
        check["id"], lint["id"] = lint["id"], check["id"]
        self.pin("--expect", version, rc=2)

    def test_expired_preflight_and_copy_stop_before_io(self):
        from dlc import tasks
        from dlc.ledger import Refused
        with self.assertRaisesRegex(Refused, "wall time"):
            tasks.sources(self.repo, ["."], {}, 0)
        target = self.tmp / "copy"
        with self.assertRaisesRegex(Refused, "wall time"):
            tasks.copy_files(self.repo, target, {"src": None}, 0)
        self.assertFalse(target.exists())

    def test_redundant_focus_diagnostic_cannot_discard_a_running_full_check(self):
        self.spec["tasks"][-1]["argv"][-1] = "wait"
        self.pin()
        for name in ("start", "pack", "check", "lint"):
            self.run_task(name)
        self.log.unlink()
        with subprocess.Popen([*CLI, "task", PROJECT, "suite"], cwd=ROOT, env=self.env,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE) as proc:
            try:
                wait_for(self.log)
                self.run_task("lint", "--fresh", self.question, rc=2)
            finally:
                self.release()
                out, err = proc.communicate(timeout=5)
        self.assertEqual(proc.returncode, 0, (out, err))
        self.assertTrue(self.run_task("suite")["cached"])
        self.assertEqual(self.log.read_text(), "suite\n")

    def test_failures_survive_handoffs_and_reverts_with_one_diagnostic(self):
        self.spec["tasks"][3]["argv"][-1] = "fail"
        self.pin()
        self.run_task("start")
        self.run_task("lint", rc=1)
        self.run_task("lint", rc=2)
        file = self.repo / "drafts.py"
        original = file.read_bytes()
        file.write_text("different")
        self.run_task("lint", rc=1)
        file.write_bytes(original)
        self.run_task("lint", rc=2)
        self.run_task("lint", "--fresh", self.question, rc=1)
        self.question.write_text(json.dumps(dict(question="Run again?", observation="Repeated.")))
        self.run_task("lint", "--fresh", self.question, rc=2)
        self.assertEqual(self.log.read_text().splitlines().count("lint"), 3)

    def waiting(self):
        self.spec["tasks"][1]["argv"][-1] = "wait"
        self.pin()
        self.run_task("start")
        self.log.unlink()
        proc = subprocess.Popen([*CLI, "task", PROJECT, "pack"], cwd=ROOT, env=self.env,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True)
        self.addCleanup(proc.__exit__, None, None, None)
        wait_for(self.log)
        return proc

    def release(self):
        self.log.with_suffix(".release").touch()

    def test_atomic_busy_even_on_changed_inputs_and_independent_progress(self):
        proc = self.waiting()
        busy = self.run_task("pack", rc=2)
        self.assertEqual(busy["status"], "running")
        self.assertIn("lint", busy["next"])
        (self.source / "value").write_text("changed during job")
        self.run_task("pack", rc=2)
        self.run_task("lint")
        self.release()
        out, err = proc.communicate(timeout=4)
        self.assertEqual(proc.returncode, 1, err)
        self.assertEqual(json.loads(out)["status"], "stale")
        self.assertEqual(self.log.read_text().splitlines(), ["pack", "lint"])
        self.run_task("check", rc=2)

    def test_lost_supervisor_never_replays_an_unknown_result(self):
        proc = self.waiting()
        proc.send_signal(signal.SIGKILL)
        proc.communicate(timeout=4)
        status = self.run_task("pack", rc=2)
        self.assertEqual(status["status"], "unknown")
        self.run_task("pack", "--fresh", self.question, rc=2)
        self.assertEqual(self.log.read_text(), "pack\n")
        self.run_task("lint")
        self.assertFalse(self.next_work()["complete"])

    def test_restored_stale_inputs_allow_only_one_evidence_backed_recovery(self):
        proc = self.waiting()
        self.run_task("lint")
        value = self.source / "value"
        value.write_text("edited mid-run")
        self.release()
        self.assertEqual(json.loads(proc.communicate(timeout=4)[0])["status"], "stale")
        value.write_text("hello")
        board = self.next_work()
        self.assertEqual(board["next"], [])
        self.assertFalse(board["complete"])
        self.assertIn("suite", board["summary"])
        self.assertIn("--fresh", self.run_task("pack", rc=2)["reason"])
        self.run_task("pack", "--fresh", self.question)
        self.run_task("pack", "--fresh", self.question, rc=2)
        self.assertTrue(self.run_task("pack")["cached"])
        self.assertEqual(self.next_work()["next"], ["check"])

    def test_signalled_tool_is_unknown(self):
        self.spec["tasks"][3]["argv"] = [PY, "-B", "killed.py"]
        self.spec["tasks"][3]["inputs"].append("killed.py")
        (self.repo / "killed.py").write_text("import os, signal; os.kill(os.getpid(), signal.SIGTERM)")
        self.pin()
        self.run_task("start")
        self.assertEqual(self.run_task("lint", rc=1)["status"], "unknown")
        self.run_task("lint", "--fresh", self.question, rc=2)

    def test_timeout_is_bounded_and_no_unrequested_retry(self):
        self.spec["tasks"][3] = self.task("lint", "focus", "wait", seconds=0.4)
        self.pin()
        self.run_task("start")
        start = time.monotonic()
        self.assertEqual(self.run_task("lint", rc=1)["status"], "timeout")
        self.assertLess(time.monotonic() - start, 3)
        self.run_task("lint", rc=2)
        self.release()
        self.run_task("lint", "--fresh", self.question)
        self.assertTrue(self.run_task("lint")["cached"])
        self.assertEqual(self.log.read_text().splitlines().count("lint"), 2)

    def test_demo_counts_real_commands_and_preserves_an_existing_directory(self):
        folder = self.tmp / "trial"
        cmd = [PY, "-B", "-m", "tests.speed_demo", "--keep", folder]
        trial = subprocess.run(cmd, cwd=ROOT, env=self.env, capture_output=True, timeout=15)
        self.assertEqual(trial.returncode, 0, trial.stderr)
        result = json.loads(trial.stdout)
        self.assertEqual(result["cold"]["executions"], ["flow", "build", "focus", "full"])
        self.assertEqual(result["repeat"]["executions"], [])
        self.assertEqual(result["repeat"]["reused"], 4)
        self.assertGreater(result["repeat"]["ms"], 0)
        self.assertNotEqual(subprocess.run(cmd, cwd=ROOT, env=self.env, capture_output=True).returncode, 0)
        self.assertEqual((folder / "launches").read_text().splitlines(), result["cold"]["executions"])

    def enroll_source(self, rc=0):
        from tests.test_progress import item, plan
        path = self.tmp / "source.json"
        path.write_text(json.dumps(plan(item("a"))))
        return self.cli("source", "enroll", PROJECT, "--repo", self.repo, "--file", path,
                        "--event", "first", rc=rc)

    def test_no_scans_diagnostics_or_plan_bypass_while_coding(self):
        from unittest.mock import patch
        from dlc import speed
        from dlc.__main__ import parser
        version = self.pin()["plan"]
        self.enroll_source()
        with patch.object(speed, "board", side_effect=AssertionError), \
                patch.object(speed.tasks, "load_plan", side_effect=AssertionError):
            for argv in (["task", PROJECT, "start"], ["task", PROJECT, "start", "--fresh", "absent"]):
                self.assertTrue(speed.dispatch(self.state, parser().parse_args(argv))["refused"])
            self.assertEqual(speed.dispatch(self.state, parser().parse_args(["next", PROJECT]))["next"], "a")
        self.pin("--expect", version, rc=2)
        self.assertFalse(self.log.exists())
        from dlc.ledger import database
        with database(self.state, True) as db:
            db.execute("DELETE FROM source")
        self.run_task("start", rc=2)
        self.assertFalse(self.log.exists())

    def test_enrollment_during_preparation_invalidates_claim(self):
        from unittest.mock import patch
        from dlc import speed
        from dlc.__main__ import parser
        self.pin()
        original = speed.board

        def race(*args):
            result = original(*args)
            self.enroll_source()
            return result

        with patch.object(speed, "board", race):
            result = speed.dispatch(self.state, parser().parse_args(["task", PROJECT, "start"]))
        self.assertTrue(result["refused"])
        self.assertFalse(self.log.exists())

    def test_enrollment_cannot_cover_a_running_job_or_existing_plan(self):
        proc = self.waiting()
        try:
            self.enroll_source(rc=2)
        finally:
            self.release()
            proc.communicate(timeout=5)
        self.assertEqual(proc.returncode, 0)

    def test_lost_source_before_pin_cannot_be_treated_as_unenrolled(self):
        from dlc.ledger import database
        self.enroll_source()
        with database(self.state, True) as db:
            db.execute("DELETE FROM source WHERE project=?", (PROJECT,))
        self.pin(rc=2)
        self.enroll_source(rc=2)
        self.run_task("start", rc=2)
        self.assertFalse(self.log.exists())

    def test_existing_mode_refuses_enrollment(self):
        self.spec["mode"] = "existing"
        self.spec["tasks"][0] = self.task("before", "baseline")
        self.pin()
        self.enroll_source(rc=2)
        self.run_task("before")
        self.assertEqual(self.log.read_text(), "before\n")
