import json
import os
import sqlite3
import subprocess

from dlc import ledger, policy
from tests.support import CHANGE, CLI, PAIR, PY, ROOT, Sandbox, wait_for


class Limits(Sandbox):
    def test_diagnosis_retains_failure_and_points_to_fresh_trace(self):
        failed = self.edit(self.register())
        result = self.invoke(*self.args("diagnose", failed, "--why", "repeat original input"))
        self.assertEqual(result.returncode, 3)
        diagnosis = json.loads(result.stdout)
        self.assertEqual(diagnosis["reason"], failed["reason"])
        self.assertIn("evidence", diagnosis["next"].lower())
        self.assertNotIn("reproduce", diagnosis["next"].lower())
        self.assertNotIn(b"None", result.stderr)

    def hold(self, state, actor="owner", rc=0):
        return self.cli(*self.args("hold", state, "--evidence", "unsafe write in shared storage",
                                   actor=actor), rc=rc)

    def test_early_hold_stops_without_spending_a_patch(self):
        ready = self.register()
        self.hold(ready, "editor", rc=2)
        hold = self.hold(ready)
        self.assertEqual((hold["phase"], hold["failures"]), ("review_required", 0))
        self.edit(hold, "bad", rc=2)
        self.assertFalse(self.marker.exists())
        approved = self.grant(hold)
        good = self.edit(approved, "good", rc=0)
        stopped = self.hold(good, "peer")
        self.assertEqual(stopped["phase"], "terminal")
        self.hold(stopped, rc=2)
        self.edit(stopped, rc=2)

    def test_reviewer_can_hold_first_failure_but_not_an_open_incident(self):
        failed = self.edit(self.register())
        held = self.hold(failed, "peer")
        self.assertEqual((held["phase"], held["failures"]), ("review_required", 1))
        self.edit(held, rc=2)
        self.hold(held, rc=2)

    def test_handoff_oscillation_and_no_third_process(self):
        original = self.register()
        first = self.edit(original, "swap")
        self.assertEqual(first["last_result"]["checks"], {"original": "pass", "edits": "fail"})
        self.assertEqual(first["failures"], 1)
        self.edit(first, "bad", rc=2)
        self.edit(original, "bad", rc=2)
        self.cli("register", *PAIR, "--repo", self.repo, "--owner", "other", "--reviewer", "peer",
                 "--original", "missing", "--preserve", "other=missing", rc=2)
        self.git("symbolic-ref", "HEAD", "refs/heads/handoff")
        self.git("update-ref", "HEAD", self.base)
        self.env["HOME"] = str(self.tmp / "another-session")
        handoff = self.cli("status", *PAIR)
        self.assertEqual(handoff["version"], first["version"])
        ready = self.fresh(handoff)
        self.edit(ready, "swap", rc=2)
        second = self.edit(ready, "bad", actor="new-agent")
        self.assertEqual(second["failures"], 2)
        self.assertEqual(second["reason"], "alternating regression")
        self.assertEqual(second["phase"], "review_required")
        self.edit(second, "good", rc=2)
        self.edit(ready, "good", rc=2)
        self.assertEqual(self.marker.read_text().splitlines(), ["swap", "bad"])
        self.assertEqual(self.git("status", "--porcelain"), "")
        # A second behavior and another project with the same behavior are independent.
        for pair in [(PAIR[0], "another"), ("demo/other", PAIR[1])]:
            other = self.register(pair=pair)
            self.edit(other, "good", pair=pair, rc=0)
        history = self.cli("history", *PAIR)
        self.assertEqual(sum(e["event"] == "reserved" and e["mode"] == "run"
                             for e in history["events"]), 2)

    def test_stale_trace_and_duplicate_result(self):
        initial = self.register()
        trace = self.tmp / "trace"
        trace.write_text("old data")
        os.utime(trace, (1, 1))
        failed = self.edit(initial)
        evidence = ("--trace", trace, "--challenge", "challenge assumption")
        self.cli(*self.args("evidence", failed, *evidence), rc=2)
        diag = self.cli(*self.args("diagnose", failed, "--why", "same input"), rc=3)
        self.cli(*self.args("evidence", diag, *evidence), rc=2)
        trace.write_text("   ")
        self.cli(*self.args("evidence", diag, *evidence), rc=2)
        trace.write_bytes((self.state / failed["last_result"]["id"] / "original.out").read_bytes())
        self.cli(*self.args("evidence", diag, *evidence), rc=2)
        with ledger.database(self.state, True) as db:
            _, current = ledger.read(db, PAIR)
            with self.assertRaises(ledger.Refused):
                policy.finish(db, current, failed["last_result"]["id"], failed["last_result"])
        self.assertEqual(self.cli("status", *PAIR), diag)

    def test_one_live_reservation_and_other_behavior_not_locked(self):
        first = self.register()
        other = ("demo/notes", "other")
        independent = self.register(pair=other)
        release = self.tmp / "go"
        argv = self.args("run", first, "--why", "slow change", "--", *CHANGE, "wait",
                         self.marker, release)
        with subprocess.Popen([*CLI, *argv], cwd=ROOT, env=self.env, stdout=subprocess.PIPE) as proc:
            try:
                wait_for(self.marker)
                active = self.cli("status", *PAIR)
                self.assertEqual(active["phase"], "running")
                self.edit(first, "bad", rc=2)
                self.edit(active, "bad", rc=2)
                self.cli(*self.args("reconcile", active, "--evidence", "still working",
                                    actor="owner"), rc=2)
                self.edit(independent, "good", pair=other, rc=0)
            finally:
                release.touch()
            output = json.loads(proc.communicate(timeout=5)[0])
        self.assertEqual(proc.returncode, 1)
        self.assertEqual(output["failures"], 1)
        self.assertEqual(self.marker.read_text().splitlines(), ["wait", "good"])

    def finding(self, record, code="retry", rc=0):
        return self.cli(*self.args("finding", record, "--id", code,
                                   "--evidence", "retry duplicates the write", actor="peer"), rc=rc)

    def stopped(self):
        baseline = self.finding(self.register())
        self.finding(baseline, rc=2)
        regressed = self.edit(baseline)
        stop = self.finding(regressed)
        self.assertEqual(stop["phase"], "review_required")
        self.assertEqual(stop["failures"], 1)
        self.assertIn("recurring", stop["reason"])
        self.edit(stop, "good", rc=2)
        return stop

    def grant(self, stop):
        proof = ("--structural", "shared write path", "--evidence", "two callers lack an edit ID")
        scope = ("--scope", "replace identity", "--evidence", "owner decision 34")
        for actor in ("editor", "owner"):
            self.cli(*self.args("review", stop, *proof, actor=actor), rc=2)
        self.cli(*self.args("review", stop, "--structural", "id", "--evidence", " ", actor="peer"), rc=2)
        self.cli(*self.args("authorize", stop, *scope, actor="owner"), rc=2)
        reviewed = self.cli(*self.args("review", stop, *proof, actor="peer"))
        self.edit(reviewed, "good", rc=2)
        self.cli(*self.args("authorize", reviewed, *scope, actor="peer"), rc=2)
        approved = self.cli(*self.args("authorize", reviewed, *scope, actor="owner"))
        self.cli(*self.args("authorize", reviewed, *scope, actor="owner"), rc=2)
        self.assertEqual(approved["phase"], "redesign_ready")
        return approved

    def test_recurring_finding_and_failed_replacement_terminal(self):
        approved = self.grant(self.stopped())
        result = self.edit(approved, "swap")
        self.assertTrue(result["last_result"]["redesign"])
        self.assertEqual(result["phase"], "terminal")
        self.assertEqual(result["failures"], 1)
        self.edit(result, "good", rc=2)
        self.cli(*self.args("review", result, "--structural", "retry", "--evidence", "x",
                            actor="peer"), rc=2)
        self.assertEqual(self.marker.read_text().splitlines(), ["bad", "swap"])

    def test_missing_editor_does_not_restore_a_redesign(self):
        approved = self.grant(self.hold(self.register("--tokens", "100")))
        end = self.edit(approved, command=[self.tmp / "missing-editor"])
        self.assertEqual((end["phase"], end["tokens_left"]), ("terminal", 100))
        self.cli(*self.args("reconcile", end, "--evidence", "no launch", actor="owner"), rc=2)
        self.edit(end, "good", rc=2)
        self.assertFalse(self.marker.exists())

    def test_two_failures_without_oscillation_and_verified_replacement(self):
        failed = self.edit(self.register())
        stop = self.edit(self.fresh(failed), why="different hypothesis")
        self.assertEqual(stop["phase"], "review_required")
        self.assertEqual(stop["failures"], 2)
        self.edit(stop, "good", rc=2)
        replacement = self.edit(self.grant(stop), "good", rc=0)
        self.assertTrue(replacement["last_result"]["redesign"])
        self.assertEqual(replacement["phase"], "verified")
        self.edit(replacement, "bad", rc=2)
        self.assertEqual(self.finding(replacement)["phase"], "terminal")

    def test_decline_and_role_separation(self):
        self.register("--reviewer", "owner", rc=2)
        stopped = self.stopped()
        end = self.cli(*self.args("review", stopped, "--decline", "--evidence", "inconclusive",
                                  actor="peer"))
        self.assertEqual(end["phase"], "terminal")
        self.edit(end, "good", rc=2)

    def test_only_a_tested_repair_spends_its_hypothesis(self):
        initial = self.register()
        why = "identify the edit by draft and version"
        diag = self.cli(*self.args("diagnose", initial, "--why", why), rc=3)
        setup = self.edit(diag, command=[self.tmp / "missing-editor"], why=why)
        ready = self.cli(*self.args("reconcile", setup, "--evidence", "unavailable tool", actor="owner"))
        noop = self.edit(ready, "noop", why=why)
        ready = self.cli(*self.args("reconcile", noop, "--evidence", "no diff", actor="owner"))
        failed = self.edit(ready, "bad", why=why)
        self.edit(self.fresh(failed), "good", why=why, rc=2)
        self.assertEqual(self.marker.read_text().splitlines(), ["noop", "bad"])

    def test_review_can_collect_findings_after_two_failures(self):
        first = self.edit(self.register(), "bad")
        self.finding(first, "retry")
        stop = self.edit(self.fresh(self.cli("status", *PAIR)), "swap")
        self.assertEqual(stop["phase"], "review_required")
        self.cli(*self.args("finding", stop, "--id", "other", "--evidence", "detail"), rc=2)
        extra = self.finding(stop, "retry")
        extra = self.finding(extra, "ordering")
        self.finding(extra, "ordering", rc=2)
        self.assertEqual((extra["phase"], extra["reason"], extra["failures"]),
                         ("review_required", stop["reason"], 2))
        self.edit(extra, "good", rc=2)
        self.assertEqual(self.marker.read_text().splitlines(), ["bad", "swap"])

    def test_hold_reason_survives_more_findings(self):
        stopped = self.hold(self.register())
        extra = self.finding(stopped)
        self.assertEqual((extra["phase"], extra["reason"], extra["failures"]),
                         ("review_required", stopped["reason"], 0))
        self.finding(extra, rc=2)

    def test_noop_setup_and_diagnostic_are_not_product_verdicts(self):
        initial = self.register()
        diag = self.cli(*self.args("diagnose", initial, "--why", "baseline"), rc=3)
        self.assertLess(diag["wall_ms_left"], initial["wall_ms_left"])
        noop = self.edit(diag, "noop")
        self.assertLess(noop["wall_ms_left"], diag["wall_ms_left"])
        self.assertEqual(noop["phase"], "paused")
        self.hold(noop, rc=2)
        self.assertEqual(noop["failures"], 0)
        self.assertIn("no change", noop["reason"])
        self.edit(noop, "good", rc=2)
        ready = self.cli(*self.args("reconcile", noop, "--evidence", "no files changed", actor="owner"))
        missing = self.edit(ready, "missing", command=["/missing-dlc-command"])
        self.assertEqual(missing["failures"], 0)
        self.assertEqual(missing["phase"], "paused")
        self.assertLess(missing["wall_ms_left"], ready["wall_ms_left"])
        self.assertEqual(self.invoke("export", *PAIR, "--expect", missing["version"]).stdout, b"")

    def test_unreadable_missing_and_invalid_state(self):
        row = self.register()
        path = self.state / "ledger.db"
        self.cli("init", rc=2)
        path.chmod(0)
        self.edit(row, rc=2)
        path.chmod(0o600)
        with sqlite3.connect(path) as conn:
            conn.execute("UPDATE cases SET body=?", (b'{"phase":"ready"}',))
        self.edit(row, rc=2)
        path.write_bytes(b"broken")
        self.edit(row, rc=2)
        path.unlink()
        self.edit(row, rc=2)
        self.assertFalse(path.exists())
        self.assertFalse(self.marker.exists())
        self.env["DLC_STATE"] = str(self.repo / "unsafe")
        self.cli("init", rc=2)
        self.assertFalse((self.repo / "unsafe").exists())

    def test_missing_platform_fails_before_spawn(self):
        from unittest.mock import patch
        from dlc.process import group
        with patch("dlc.process.os") as fake, patch("dlc.process.subprocess.Popen") as start:
            fake.__class__ = object
            del fake.waitid
            with self.assertRaises(ledger.Refused):
                with group([PY], self.repo, {}, 0):
                    pass
            start.assert_not_called()
