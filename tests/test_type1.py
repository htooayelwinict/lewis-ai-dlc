"""Disposable integrated trial. A real compiled flow runs only after coding and repair."""

import json

from tests.support import PAIR, PY
from tests.test_progress import item, plan, written
from tests.test_speed import PROJECT, SpeedFixture


FLOW = """import json, py_compile, runpy, sys
from pathlib import Path
log, mode = sys.argv[1:]
with Path(log).open("a") as stream:
    stream.write("start\\n")
target = "drafts.py"
if mode == "port":
    target = py_compile.compile(target, cfile="trial.pyc", doraise=True)
save = runpy.run_path(target)["save"]
rows = []
for version in [1, 1, 2]:
    save(rows, "draft", version)
actual = json.dumps(rows)
Path(log + ".observed").write_text(actual)
assert actual == Path("reference").read_text()
"""


class Trial(SpeedFixture):
    version = None
    event = 0

    def views(self):
        result = self.cli("progress", PROJECT)
        self.assertEqual(result, self.next_work())
        return result

    def send(self, operation="update", **data):
        self.event += 1
        path = self.tmp / "edit.json"
        path.write_text(json.dumps(data))
        args = ["--expect", self.version] if self.version else ["--repo", self.repo]
        result = self.cli("source", operation, PROJECT, "--event", str(self.event), "--file", path, *args)
        self.version = result["version"]
        self.assertEqual(self.views(), result)
        return result

    def test_new_build(self):
        self.trial("new")

    def test_compiled_port(self):
        self.trial("port")

    def trial(self, mode):
        self.spec["tasks"][0].update(argv=[PY, "-B", "flow.py", str(self.log), mode],
                                     inputs=["flow.py", "drafts.py", "reference"])
        self.send("enroll", **plan(item("save", tests=["flow.py"], priority=5),
                                   item("cli", paths=["tool.py"], tests=["reference"])))
        self.send(id="save", milestone="handler", ref={"file": "drafts.py", "symbol": "save"},
                  change="save handler connected")
        self.send(id="save", seconds=900, next="wire format")
        self.send(id="save", owner="bob")
        stalled = self.send(id="save", seconds=900, blocker="response format")
        self.assertEqual(stalled["next"], "cli")
        self.assertEqual(stalled["tasks"]["save"]["seconds"], 1800)
        self.run_task("start", rc=2)
        self.run_task("start", "--fresh", self.question, rc=2)
        reference = '[["draft", 1], ["draft", 2]]'
        (self.repo / "reference").write_text(reference)
        self.send(**dict(written("cli"), paths=["tool.py"], tests=["reference"], ref={"diff": "cli1"}))
        self.assertIsNone(self.views()["next"])
        resumed = self.send(id="save", resume={"evidence": "version example"}, next="connect flow")
        (self.repo / "flow.py").write_text(FLOW)
        self.send(**dict(written("save"), tests=["flow.py"], attempt=resumed["tasks"]["save"]["attempt"]))
        self.send(finding=dict(id=PAIR[1], impact="duplicate drafts", owner="owner",
                               affected=["save"], needs=[]))
        self.assertEqual(self.send("assemble", candidate="c1")["phase"], "repairs")
        self.run_task("start", rc=2)
        self.assertFalse(self.log.exists())

        # Include the declared test in the standalone verification snapshot.
        self.git("update-ref", "HEAD", self.revision())
        # Real supervised repair with fixed original and preservation checks.
        case = self.register()
        verified = self.edit(case, "good", rc=0)
        self.assertEqual(verified["phase"], "verified")
        patch = self.invoke("export", *PAIR, "--expect", verified["version"])
        self.assertEqual(patch.returncode, 0, patch.stderr)
        self.git("apply", "-", data=patch.stdout)
        # The direct-reuse control must match the private standalone checkout.
        for name in ("drafts.py", "flow.py"):
            (self.repo / name).chmod(0o600)
        self.send("assemble", candidate="c2")
        self.send(resolve=PAIR[1], evidence="original and edits passed on c2")
        self.assertFalse(self.log.exists())
        self.pin("--candidate", "wrong", rc=2)
        pinned = self.pin("--candidate", "c2")
        for name in ("start", "pack", "check", "lint", "suite"):
            self.run_task(name)
        self.assertTrue(self.views()["complete"])
        observed = self.log.with_suffix(".observed").read_text()
        self.assertEqual(observed, reference)
        self.assertFalse((self.repo / "trial.pyc").exists())
        self.assertEqual(self.log.read_text().splitlines(), ["start", "pack", "check", "lint", "suite"])
        print(json.dumps(dict(mode=mode, observed=observed, reference=reference, routine_before=0,
                              routine_after=5, repair=verified["phase"], release="none")))

        # A missing integration found in verification closes the guard again.
        (self.repo / "drafts.py").write_text("# missing save")
        self.assertFalse(self.views()["complete"])
        reopened = self.send(id="save", state="ready", reason="save removed")
        self.assertEqual(reopened["summary"], "1/2 written (50%)")
        self.pin("--expect", pinned["plan"], "--candidate", "c2", rc=2)
        self.run_task("start", rc=2)
        self.assertEqual(self.cli("status", *PAIR), verified)
        self.assertEqual(len(self.log.read_text().splitlines()), 5)

    def test_unresolved_common_input_does_not_launch_or_open_repairs(self):
        self.send("enroll", **plan(item("one")))
        view = self.send(id="one", seconds=1800, blocker="unknown schema")
        self.assertIsNone(view["next"])
        self.assertEqual(view["phase"], "coding")
        self.run_task("start", rc=2)
        self.assertFalse(self.log.exists())

    def assemble_simple(self):
        self.send("enroll", **plan(item("a", tests=["tool.py"])))
        self.send(**dict(written("a"), tests=["tool.py"]))
        self.send("assemble", candidate="first")

    def test_changed_candidate_exposes_pin_and_rechecks_affected_evidence(self):
        self.assemble_simple()
        original = self.pin("--candidate", "first")["plan"]
        self.run_task("start")
        self.run_task("lint")
        (self.repo / "drafts.py").write_text("# different implementation")
        changed = self.send("assemble", candidate="second")
        self.assertEqual(changed["verification"], "blocked")
        self.assertEqual(changed.get("plan"), original)
        self.pin("--candidate", "second", "--expect", changed["plan"])
        self.assertTrue(self.run_task("start")["cached"])
        self.assertFalse(self.run_task("lint")["cached"])
        self.assertEqual(self.log.read_text().splitlines(), ["start", "lint", "lint"])

    def test_unverified_case_cannot_be_resolved_by_a_note(self):
        from dlc import progress, ledger
        self.assemble_simple()
        self.send(finding=dict(id=PAIR[1], impact="duplicate", owner="owner", affected=["a"], needs=[]))
        case = self.register()
        self.edit(case, "bad")
        with self.assertRaises(ledger.Refused):
            progress.change(self.state, PROJECT, "update", "falseclaim", self.version,
                            dict(resolve=PAIR[1], evidence="same failure"))
        self.assertEqual(self.views()["phase"], "repairs")

    def test_tool_missing_after_pin_keeps_source_count(self):
        import shutil
        self.assemble_simple()
        program = self.tmp / "temporary-python"
        shutil.copy2(PY, program)
        self.spec["tasks"][0]["argv"][0] = str(program)
        self.pin("--candidate", "first")
        program.unlink()
        view = self.views()
        self.assertEqual(view["written"], 1)
        self.assertEqual(view["verification"], "blocked")
        self.assertIn("cannot find program", view["board"]["tasks"]["start"]["reason"])
        self.run_task("start", rc=2)
        self.assertFalse(self.log.exists())

    def test_reopened_and_reassembled_during_preparation_invalidates_claim(self):
        from unittest.mock import patch
        from dlc import speed
        from dlc.__main__ import parser
        self.assemble_simple()
        self.pin("--candidate", "first")
        original = speed.board

        def race(*args):
            result = original(*args)
            self.send(id="a", state="ready", reason="wiring missing")
            self.send(**dict(written("a"), tests=["tool.py"]))
            self.send("assemble", candidate="first")
            return result

        with patch.object(speed, "board", race):
            result = speed.dispatch(self.state, parser().parse_args(["task", PROJECT, "start"]))
        self.assertTrue(result["refused"])
        self.assertFalse(self.log.exists())

    def test_failed_check_keeps_all_written_credit(self):
        self.assemble_simple()
        self.spec["tasks"][0]["argv"][-1] = "fail"
        self.pin("--candidate", "first")
        self.run_task("start", rc=1)
        view = self.views()
        self.assertEqual((view["verification"], view["written"], view["percent"]), ("failed", 1, 100))
        self.assertFalse(view["complete"])

    def test_ordered_queue_and_late_finding(self):
        from dlc import progress, ledger
        self.assemble_simple()
        pin = self.pin("--candidate", "first")
        self.send(finding=dict(id="schema", impact="schema gap", affected=["a"], owner="alice", needs=[]))
        view = self.send(finding=dict(id="save", impact="lost draft", affected=["a"], owner="bob",
                                      needs=["schema"]))
        self.assertEqual(view["queued"], ["schema", "save"])
        with self.assertRaises(ledger.Refused):
            progress.change(self.state, PROJECT, "update", "early", self.version,
                            dict(resolve="save", evidence="unproven"))
        self.send(resolve="schema", evidence="schema fixture and preservation passed")
        self.run_task("start", rc=2)
        self.assertFalse(self.log.exists())
        view = self.send(resolve="save", evidence="draft fixture and preservation passed")
        self.assertEqual(view["plan"], pin["plan"])
        self.run_task("start")
        self.assertEqual(self.log.read_text(), "start\n")

    def verified_repair(self, apply=True):
        self.git("update-ref", "HEAD", self.revision())
        self.assemble_simple()
        self.send(finding=dict(id=PAIR[1], impact="duplicate", owner="owner", affected=["a"], needs=[]))
        verified = self.edit(self.register(), "good", rc=0)
        if apply:
            patch = self.invoke("export", *PAIR, "--expect", verified["version"])
            self.assertEqual(patch.returncode, 0)
            self.git("apply", "-", data=patch.stdout)
            for name in ("drafts.py", "tool.py"):
                (self.repo / name).chmod(0o600)
            self.send("assemble", candidate="fixed")
            self.send(resolve=PAIR[1], evidence="passed original and preservation")
        return verified

    def revoke(self, verified):
        revoked = self.cli(*self.args("finding", verified, "--id", "review1",
                                      "--evidence", "missing case", actor="peer"))
        self.assertEqual(revoked["phase"], "evidence_required")
        return revoked

    def test_r1_revocation_reopens_dependents_and_allows_same_id_recovery(self):
        verified = self.verified_repair()
        self.send(finding=dict(id="display", impact="display", owner="owner", affected=["a"], needs=[PAIR[1]]))
        self.send(resolve="display", evidence="display passed")
        self.pin("--candidate", "fixed")
        revoked = self.revoke(verified)
        self.assertEqual(self.views()["queued"], [PAIR[1], "display"])
        self.run_task("start", rc=2)
        self.assertFalse(self.log.exists())
        replacement = self.edit(self.fresh(revoked), "good", why="check exact version keys", rc=0)
        self.assertEqual(replacement["failures"], 1)
        self.assertEqual(self.views()["queued"], [PAIR[1], "display"])
        self.send(resolve=PAIR[1], evidence="reverified")
        self.assertEqual(self.views()["queued"], ["display"])
        self.send(resolve="display", evidence="rechecked")
        self.run_task("start")
        self.assertEqual(self.log.read_text(), "start\n")

    def dispatch_at_boundary(self, name="start", *options):
        from dlc import speed, ledger
        from dlc.__main__ import parser
        args = parser().parse_args(["task", PROJECT, name, *map(str, options)])
        try:
            return speed.dispatch(self.state, args)
        except ledger.Refused as exc:
            return dict(refused=True, reason=str(exc))

    def test_r1_revoked_between_read_and_claim(self):
        from unittest.mock import patch
        from dlc import speed
        verified = self.verified_repair()
        self.pin("--candidate", "fixed")
        original = speed.board

        def trigger(*args):
            result = original(*args)
            if len(args) == 3:
                self.revoke(verified)
            return result

        with patch.object(speed, "board", trigger):
            self.assertTrue(self.dispatch_at_boundary().get("refused"))
        self.assertFalse(self.log.exists())

    def test_r2_scratch_only_patch_cannot_resolve(self):
        from dlc import progress, ledger
        self.verified_repair(apply=False)
        with self.assertRaises(ledger.Refused):
            progress.change(self.state, PROJECT, "update", "premature", self.version,
                            dict(resolve=PAIR[1], evidence="scratch passed"))
        self.assertEqual(self.views()["queued"], [PAIR[1]])

    def test_r2_changed_affected_source_invalidates_only_related_resolutions(self):
        self.send("enroll", **plan(item("a", tests=[]), item("b", paths=["tool.py"], tests=[])))
        self.send(**dict(written("a"), tests=[]))
        self.send(**dict(written("b"), paths=["tool.py"], tests=[]))
        self.send("assemble", candidate="initial")
        for name, task, needs in (("save", "a", []), ("cli", "b", []), ("display", "b", ["save"])):
            self.send(finding=dict(id=name, owner="owner", impact="issue", affected=[task], needs=needs))
            self.send(resolve=name, evidence="verified")
        (self.repo / "drafts.py").write_text("# new behavior")
        changed = self.send("assemble", candidate="updated")
        self.assertEqual(changed["queued"], ["save", "display"])
        self.assertEqual(changed["queue"]["cli"]["resolution"], "verified")

    def test_r2_reverted_repair_must_be_applied_again(self):
        from dlc import progress, ledger
        original = (self.repo / "drafts.py").read_bytes()
        self.verified_repair()
        (self.repo / "drafts.py").write_bytes(original)
        changed = self.send("assemble", candidate="reverted")
        self.assertEqual(changed["queued"], [PAIR[1]])
        with self.assertRaises(ledger.Refused):
            progress.change(self.state, PROJECT, "update", "replay", self.version,
                            dict(resolve=PAIR[1], evidence="previously passed"))

    def test_r3_reject_image_changed_during_inventory_even_if_restored(self):
        from unittest.mock import patch
        from dlc import speed
        self.assemble_simple()
        self.pin("--candidate", "first")
        tool = self.repo / "tool.py"
        old = tool.read_text()
        original = speed.board

        def race(*args):
            tool.write_text(old + "\n# changed after inventory")
            try:
                return original(*args)
            finally:
                tool.write_text(old)

        with patch.object(speed, "board", race):
            self.assertTrue(self.dispatch_at_boundary().get("refused"))
        self.assertFalse(self.log.exists())

    def test_r3_prepared_cache_and_diagnostic_cannot_cross_edit(self):
        from unittest.mock import patch
        from dlc import speed
        self.assemble_simple()
        self.pin("--candidate", "first")
        self.run_task("start")
        self.run_task("lint")
        original = speed.board
        tool = self.repo / "tool.py"
        old = tool.read_text()

        def race(*args):
            prepared = original(*args)
            tool.write_text(old + "\n# changed after board")
            return prepared

        for options in ([], ["--fresh", self.question]):
            with self.subTest(options=options), patch.object(speed, "board", race):
                tool.write_text(old)
                self.assertTrue(self.dispatch_at_boundary("lint", *options).get("refused"))
                self.assertEqual(self.log.read_text().splitlines(), ["start", "lint"])

    def test_r3_post_execution_drift_cannot_pass(self):
        from unittest.mock import patch
        from dlc import speed
        self.assemble_simple()
        self.pin("--candidate", "first")
        original = speed.perform

        def race(*args):
            original(*args)
            (self.repo / "drafts.py").write_text("# changed before acceptance")

        with patch.object(speed, "perform", race):
            self.assertEqual(self.dispatch_at_boundary()["status"], "stale")
        self.assertFalse(self.views()["complete"])

    def test_r3_changed_tool_never_starts_under_old_pin(self):
        from unittest.mock import patch
        from dlc import speed
        self.assemble_simple()
        self.pin("--candidate", "first")
        original = speed.board
        tool = self.repo / "tool.py"

        def race(*args):
            if len(args) == 3:
                tool.write_text(tool.read_text().replace('f.write(name', 'f.write("changed-" + name'))
            return original(*args)

        with patch.object(speed, "board", race):
            result = self.dispatch_at_boundary()
        self.assertFalse(self.log.exists(), result)
        self.assertTrue(result.get("refused"))

    def test_d_damaged_patch_and_log_reopen_dependents(self):
        verified = self.verified_repair()
        self.send(finding=dict(id="display", impact="display", owner="owner", affected=["a"], needs=[PAIR[1]]))
        self.send(resolve="display", evidence="display passed")
        self.pin("--candidate", "fixed")
        self.run_task("start")
        directory = self.state / verified["last_result"]["id"]
        for name in ("candidate.diff", "original.out"):
            with self.subTest(name=name):
                path = directory / name
                original = path.read_bytes()
                if name == "candidate.diff":
                    path.write_bytes(b"damaged")
                else:
                    path.unlink()
                try:
                    self.assertEqual(self.views()["queued"], [PAIR[1], "display"])
                    self.run_task("start", rc=2)
                    self.run_task("pack", rc=2)
                    self.run_task("start", "--fresh", self.question, rc=2)
                    self.assertEqual(self.log.read_text(), "start\n")
                finally:
                    path.write_bytes(original)
                    path.chmod(0o600)

    def test_d_revocation_during_execution(self):
        from unittest.mock import patch
        from dlc import speed
        verified = self.verified_repair()
        self.pin("--candidate", "fixed")
        original = speed.perform

        def revoke_during(*args):
            self.revoke(verified)
            original(*args)

        with patch.object(speed, "perform", revoke_during):
            self.assertEqual(self.dispatch_at_boundary()["status"], "stale")
        self.assertEqual(self.views()["queued"], [PAIR[1]])

    def prepare_cases(self, names, *, conflict=False, preservation=False, private_config=False, mixed=False):
        self.initial = "left = 0\n" + "# unchanged\n" * 8 + "right = 0\n"
        target = self.repo / "drafts.py"
        target.write_text(self.initial)
        target.chmod(0o600)
        (self.repo / "config").chmod(0o600)
        self.git("update-ref", "HEAD", self.revision())
        self.send("enroll", **plan(item("a", config=["config"], tests=[]),
                                   item("b", paths=["tool.py"], tests=[])))
        self.send(**dict(written("a"), tests=[]))
        self.send(**dict(written("b"), paths=["tool.py"], tests=[]))
        self.send("assemble", candidate="base")
        self.starts = self.tmp / "check-starts"
        for name in names:
            pair = (PROJECT, name)
            self.send(finding=dict(id=name, impact="zero value", owner="owner", affected=["a"], needs=[]))
            key = "left" if conflict else name
            value = 2 if conflict and name == "right" else 1
            check = self.tmp / (name + ".py")
            check.write_text(f"""import runpy
from pathlib import Path
with Path({str(self.starts)!r}).open('a') as log:
    log.write('{name}\\n')
ok = runpy.run_path('drafts.py')['{key}'] == {value} and Path('config').read_text() == 'debug'
if {private_config}:
    ok = ok and (Path('config').stat().st_mode & 0o777) == 0o600
raise SystemExit(0 if ok else 10)
""")
            preserve = self.tmp / "preserve.py"
            preserve.write_text("import runpy\nd = runpy.run_path('drafts.py')\n" +
                                ("raise SystemExit(10 if d['left'] and d['right'] else 0)\n"
                                 if preservation else "assert 'left' in d and 'right' in d\n"))
            owner = "other" if mixed and name == "right" else "owner"
            case = self.cli("register", *pair, "--repo", self.repo, "--owner", owner, "--reviewer", "peer",
                            "--original", check, "--preserve", f"keep={preserve}")
            new = self.initial.replace(key + " = 0", key + f" = {value}")
            command = [PY, "-c", f"from pathlib import Path; Path('drafts.py').write_text({new!r})"]
            self.edit(case, pair=pair, command=command, why="set value", rc=0)
        self.starts.write_text("")
        target.write_text(self.initial.replace(" = 0", " = 1") if len(names) > 1 else
                          self.initial.replace("left = 0", "left = 1"))
        self.send("assemble", candidate="fixed")

    def verify_group(self, *names, candidate="fixed", actor="peer", rc=0, version=None):
        args = [arg for name in names for arg in ("--finding", name)]
        return self.cli("source", "verify", PROJECT, "--by", actor, "--candidate", candidate,
                        "--expect", version or self.version, *args, rc=rc)

    def test_e_changed_configuration_cannot_reuse_old_proof(self):
        from dlc import progress, ledger
        self.prepare_cases(["left"])
        self.send(resolve="left", evidence="matching standalone repair")
        self.send(finding=dict(id="independent", impact="toolbar", owner="owner", affected=["b"], needs=[]))
        self.send(resolve="independent", evidence="preserved")
        (self.repo / "config").write_text("release")
        self.assertEqual(self.send("assemble", candidate="release")["queued"], ["left"])
        with self.assertRaises(ledger.Refused):
            progress.change(self.state, PROJECT, "update", "stale", self.version,
                            dict(resolve="left", evidence="old note"))
        self.assertEqual(self.starts.read_text(), "")
        self.verify_group("left", candidate="release", actor="owner", rc=2)
        self.assertEqual(self.starts.read_text(), "")
        verdict = self.verify_group("left", candidate="release", rc=1)
        self.assertEqual(verdict["results"]["left"]["checks"], {"original": "fail", "keep": "pass"})
        self.assertEqual(self.verify_group("left", candidate="release", rc=1)["id"], verdict["id"])
        self.assertEqual(self.views()["queued"], ["left"])
        self.assertEqual(self.starts.read_text(), "left\n")

    def test_f_compatible_edits_share_one_verified_candidate(self):
        from dlc import progress, ledger
        self.prepare_cases(["left", "right"])
        with self.assertRaises(ledger.Refused):
            progress.change(self.state, PROJECT, "update", "alone", self.version,
                            dict(resolve="left", evidence="standalone"))
        self.assertEqual(self.views()["queued"], ["left", "right"])
        self.assertFalse(self.starts.read_text())
        verdict = self.verify_group("right", "left")
        self.assertEqual(verdict["status"], "passed")
        self.assertEqual(self.verify_group("left", "right")["id"], verdict["id"])
        view = self.views()
        self.assertEqual(view["queued"], [])
        for name in ("left", "right"):
            self.assertEqual(view["queue"][name]["validation"], verdict["id"])
            history = self.cli("history", PROJECT, name)["events"]
            self.assertTrue(any(e.get("validation") == verdict["id"] for e in history))
        self.assertEqual(self.starts.read_text(), "left\nright\n")

    def test_f_conflict_is_not_an_implicit_merge(self):
        self.prepare_cases(["left", "right"], conflict=True)
        self.verify_group("left", "right", rc=2)
        self.assertEqual(self.starts.read_text(), "")
        self.assertEqual(self.views()["queued"], ["left", "right"])

    def test_f_missing_change_is_rejected(self):
        self.prepare_cases(["left", "right"])
        (self.repo / "drafts.py").write_text(self.initial.replace("left = 0", "left = 1"))
        self.send("assemble", candidate="partial")
        self.verify_group("left", "right", candidate="partial", rc=2)
        self.assertEqual(self.starts.read_text(), "")

    def test_f_preservation_failure_keeps_both_open(self):
        self.prepare_cases(["left", "right"], preservation=True)
        result = self.verify_group("left", "right", rc=1)
        self.assertEqual(result["results"]["left"]["checks"]["keep"], "fail")
        self.assertEqual(self.views()["queued"], ["left", "right"])
        self.assertEqual(self.starts.read_text(), "left\nright\n")

    def test_d_proof_damaged_after_board_or_launch(self):
        from unittest.mock import patch
        from dlc import speed
        verified = self.verified_repair()
        self.pin("--candidate", "fixed")
        path = self.state / verified["last_result"]["id"] / "original.out"
        data = path.read_bytes()
        board = speed.board
        perform = speed.perform

        def during_board(*args):
            result = board(*args)
            path.write_bytes(b"changed")
            return result

        def during_action(*args):
            perform(*args)
            path.write_bytes(b"changed")

        with patch.object(speed, "board", during_board):
            self.assertTrue(self.dispatch_at_boundary()["refused"])
        self.assertFalse(self.log.exists())
        path.write_bytes(data)
        with patch.object(speed, "perform", during_action):
            self.assertEqual(self.dispatch_at_boundary()["status"], "stale")
        self.assertEqual(self.views()["queued"], [PAIR[1]])
        view = self.send(finding=dict(id="other", affected=["a"], needs=[], owner="owner", impact="other"))
        self.assertEqual(view["queue"][PAIR[1]]["history"][0]["attempt"], verified["last_result"]["id"])

    def test_e_lost_validation_claim_requires_owner_reconciliation(self):
        from unittest.mock import patch
        from dlc import runner
        from dlc.__main__ import parser
        self.prepare_cases(["left"])
        before = self.cli("status", PROJECT, "left")
        import os
        self.addCleanup(os.umask, os.umask(0o077))
        args = parser().parse_args(["source", "verify", PROJECT, "--by", "peer", "--candidate", "fixed",
                                    "--expect", self.version, "--finding", "left"])
        with patch.object(runner, "verify", side_effect=SystemExit), self.assertRaises(SystemExit):
            runner.validation(self.state, args)
        view = self.views()
        claim, = view["validations"]
        self.verify_group("left", rc=2)
        self.cli("source", "reconcile", PROJECT, "--by", "owner", "--candidate", "fixed",
                 "--validation", claim, "--expect", view["version"], "--evidence", "worker stopped")
        self.assertEqual(self.views()["validations"][claim]["status"], "unknown")
        self.assertLess(self.cli("status", PROJECT, "left")["wall_ms_left"], before["wall_ms_left"])
        self.verify_group("left", rc=2)
        self.assertEqual(self.starts.read_text(), "")

    def test_f_group_invalidated_by_lost_log(self):
        self.prepare_cases(["left", "right"])
        result = self.verify_group("left", "right")
        (self.state / result["id"] / "right_keep.out").unlink()
        self.assertEqual(self.views()["queued"], ["left", "right"])
        self.verify_group("left", "right", rc=2)
        self.assertEqual(self.starts.read_text(), "left\nright\n")

    def test_f_hold_prevents_group_start(self):
        self.prepare_cases(["left", "right"])
        case = self.cli("status", PROJECT, "right")
        self.cli("hold", PROJECT, "right", "--expect", case["version"], "--by", "peer",
                 "--evidence", "check the scope")
        self.verify_group("left", "right", rc=2)
        self.assertEqual(self.starts.read_text(), "")

    def test_e_changed_during_candidate_check_is_stale(self):
        from unittest.mock import patch
        from dlc import runner
        from dlc.__main__ import parser
        self.prepare_cases(["left"])
        original = runner.verify

        def edit(*args, **kwargs):
            original(*args, **kwargs)
            (self.repo / "config").write_text("release")

        import os
        self.addCleanup(os.umask, os.umask(0o077))
        args = parser().parse_args(["source", "verify", PROJECT, "--by", "peer", "--candidate", "fixed",
                                    "--expect", self.version, "--finding", "left"])
        with patch.object(runner, "verify", edit):
            self.assertEqual(runner.validation(self.state, args)["status"], "stale")
        self.assertEqual(self.views()["queued"], ["left"])

    def test_f_mode_change_rejected_before_checks(self):
        self.prepare_cases(["left", "right"])
        (self.repo / "drafts.py").chmod(0o755)
        self.send("assemble", candidate="changed-mode")
        self.verify_group("left", "right", candidate="changed-mode", rc=2)
        self.assertEqual(self.starts.read_text(), "")

    def test_e_concurrent_duplicate_joins_one_request(self):
        import os
        from unittest.mock import patch
        from dlc import runner
        from dlc.__main__ import parser
        self.addCleanup(os.umask, os.umask(0o077))
        self.prepare_cases(["left"])
        original = runner.verify
        receipts = []

        def join(*args, **kwargs):
            receipts.append(self.verify_group("left"))
            original(*args, **kwargs)

        args = parser().parse_args(["source", "verify", PROJECT, "--by", "peer", "--candidate", "fixed",
                                    "--expect", self.version, "--finding", "left"])
        with patch.object(runner, "verify", join):
            result = runner.validation(self.state, args)
        self.assertEqual(result["status"], "passed", result)
        self.assertEqual(receipts[0]["status"], "running")
        self.assertEqual(receipts[0]["id"], result["id"])
        self.assertEqual(self.starts.read_text(), "left\n")

    def test_bounded_e_full_permission_equivalence(self):
        self.prepare_cases(["left"], private_config=True)
        (self.repo / "config").chmod(0o644)
        self.send("assemble", candidate="readable")
        self.event += 1
        path = self.tmp / "change.json"
        path.write_text(json.dumps(dict(resolve="left", evidence="same bytes")))
        result = self.invoke("source", "update", PROJECT, "--event", str(self.event),
                             "--expect", self.version, "--file", path)
        if result.returncode == 0:
            self.pin("--candidate", "readable")
            self.run_task("start")
        self.assertFalse(self.log.exists(), "0644 configuration admitted a routine start")
        self.assertEqual(result.returncode, 2)
        self.assertEqual(self.views()["queued"], ["left"])
        verdict = self.verify_group("left", candidate="readable", rc=1)
        self.assertEqual(verdict["results"]["left"]["checks"], {"original": "fail", "keep": "pass"})
        self.assertEqual(self.starts.read_text(), "left\n")
        self.assertEqual(self.views()["queued"], ["left"])

    def test_bounded_e_runtime_only_revalidation(self):
        import os
        from unittest.mock import patch
        from dlc import progress, runner
        from dlc.__main__ import parser
        self.addCleanup(os.umask, os.umask(0o077))
        self.prepare_cases(["left"])
        self.send(resolve="left", evidence="standalone verified")
        self.send(finding=dict(id="independent", impact="toolbar", owner="owner", affected=["b"], needs=[]))
        self.send(resolve="independent", evidence="toolbar OK")
        args = parser().parse_args(["source", "verify", PROJECT, "--by", "peer", "--candidate", "fixed",
                                    "--expect", self.version, "--finding", "left"])
        with patch.object(runner, "runtime", return_value="new-interpreter"):
            self.assertEqual(progress.snapshot(progress.checked(self.state, PROJECT)[0])["queued"], ["left"])
            result = runner.validation(self.state, args)
            self.assertEqual(result["status"], "passed", result.get("reason"))
            self.assertEqual(runner.validation(self.state, args)["id"], result["id"])
            checked = progress.checked(self.state, PROJECT)[0]
            self.assertEqual(progress.snapshot(checked)["queued"], [])
            self.assertEqual(checked["queue"]["independent"]["resolution"], "toolbar OK")
        self.assertEqual(self.starts.read_text(), "left\n")
        self.assertEqual(self.views()["queued"], ["left"])

    def test_bounded_f_mixed_owners_refused_before_claim(self):
        self.prepare_cases(["left", "right"], mixed=True)
        before = [self.cli("status", PROJECT, name) for name in ("left", "right")]
        self.verify_group("left", "right", rc=2)
        self.assertEqual(self.views()["validations"], {})
        self.assertEqual([self.cli("status", PROJECT, name) for name in ("left", "right")], before)
        self.assertEqual(self.starts.read_text(), "")

    def restore_group_fixture(self):
        self.prepare_cases(["left", "right"])
        verdict = self.verify_group("left", "right")
        self.version = verdict["version"]
        config = self.repo / "config"
        config.write_text("changed")
        self.assertEqual(self.send("assemble", candidate="other")["queued"], ["left", "right"])
        config.write_text("debug")
        self.assertEqual(self.send("assemble", candidate="fixed")["queued"], ["left", "right"])
        return verdict

    def test_bounded_f_restore_links_on_exact_request(self):
        verdict = self.restore_group_fixture()
        before = [self.cli("status", PROJECT, name) for name in ("left", "right")]
        self.verify_group("left", "right", actor="owner", rc=2)
        self.verify_group("left", "right", version=verdict["expected"], rc=2)
        restored = self.verify_group("right", "left")
        self.assertEqual(restored["id"], verdict["id"])
        view = self.views()
        self.assertEqual(view["queued"], [])
        for name in ("left", "right"):
            issue = view["queue"][name]
            self.assertEqual(issue["validation"], verdict["id"])
            self.assertEqual(issue["history"][-1]["validation"], verdict["id"])
        self.assertEqual([self.cli("status", PROJECT, name) for name in ("left", "right")], before)
        self.assertEqual(self.verify_group("left", "right", version=restored["version"])["id"], verdict["id"])
        self.assertEqual(self.starts.read_text(), "left\nright\n")

    def test_restore_refuses_drift_damaged_logs_and_concurrent_revocation(self):
        from unittest.mock import patch
        from dlc import ledger, runner
        from dlc.__main__ import parser
        verdict = self.restore_group_fixture()
        config = self.repo / "config"
        config.chmod(0o644)
        self.verify_group("left", "right", rc=2)
        config.chmod(0o600)
        log = self.state / verdict["id"] / "left_original.out"
        saved = log.read_bytes()
        log.write_bytes(b"changed")
        self.verify_group("left", "right", rc=2)
        self.assertEqual(self.views()["queued"], ["left", "right"])
        log.write_bytes(saved)
        current = runner.require_current
        right = self.cli("status", PROJECT, "right")

        def revoke(*args):
            current(*args)
            self.cli("finding", PROJECT, "right", "--by", "peer", "--expect", right["version"],
                     "--id", "withdraw", "--evidence", "wrong assumption")

        args = parser().parse_args(["source", "verify", PROJECT, "--by", "peer", "--candidate", "fixed",
                                    "--expect", self.version, "--finding", "left", "--finding", "right"])
        with patch.object(runner, "require_current", revoke), self.assertRaises(ledger.Refused):
            runner.validation(self.state, args)
        self.assertEqual(self.cli("status", PROJECT, "right")["phase"], "evidence_required")
        self.assertEqual(self.views()["queued"], ["left", "right"])
        self.verify_group("left", "right", rc=2)
        self.assertEqual(self.starts.read_text(), "left\nright\n")

    def test_common_owner_can_reconcile_lost_group_but_not_retry_it(self):
        import os
        from unittest.mock import patch
        from dlc import runner
        from dlc.__main__ import parser
        self.addCleanup(os.umask, os.umask(0o077))
        self.prepare_cases(["left", "right"])
        args = parser().parse_args(["source", "verify", PROJECT, "--by", "peer", "--candidate", "fixed",
                                    "--expect", self.version, "--finding", "left", "--finding", "right"])
        with patch.object(runner, "verify", side_effect=SystemExit), self.assertRaises(SystemExit):
            runner.validation(self.state, args)
        view = self.views()
        claim, = view["validations"]
        for actor, rc in (("peer", 2), ("owner", 0)):
            self.cli("source", "reconcile", PROJECT, "--by", actor, "--candidate", "fixed",
                     "--validation", claim, "--expect", view["version"], "--evidence", "worker stopped", rc=rc)
        self.assertEqual(self.views()["validations"][claim]["status"], "unknown")
        self.verify_group("left", "right", rc=2)
        self.assertEqual(self.starts.read_text(), "")
        for name in ("left", "right"):
            self.assertNotIn("validation", self.cli("status", PROJECT, name))

    def test_runtime_drift_during_checks_still_invalidates_claim(self):
        import os
        from unittest.mock import patch
        from dlc import runner
        from dlc.__main__ import parser
        self.addCleanup(os.umask, os.umask(0o077))
        self.prepare_cases(["left"])
        self.send(resolve="left", evidence="verified on first runtime")
        original = runner.verify
        args = parser().parse_args(["source", "verify", PROJECT, "--by", "peer", "--candidate", "fixed",
                                    "--expect", self.version, "--finding", "left"])

        def change_runtime(*args, **kwargs):
            original(*args, **kwargs)
            machine.return_value = "third"

        with patch.object(runner, "runtime", return_value="second") as machine, \
                patch.object(runner, "verify", change_runtime):
            result = runner.validation(self.state, args)
        self.assertEqual(result["status"], "stale")
        self.assertEqual(self.views()["queued"], ["left"])
        self.assertEqual(self.starts.read_text(), "left\n")
