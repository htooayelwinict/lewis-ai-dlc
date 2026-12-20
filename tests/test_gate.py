import json
import os
import subprocess
from unittest.mock import patch

from dlc import ledger, runner
from dlc.__main__ import dispatch, parser
from tests.support import CLI, FIX, PAIR, ROOT, Sandbox


class GateFixture(Sandbox):
    def prepare(self):
        verified = self.edit(self.register(), "good", rc=0)
        patch = self.invoke("export", *PAIR, "--expect", verified["version"])
        self.assertEqual(patch.returncode, 0, patch.stderr)
        self.assertEqual(self.git("status", "--porcelain"), "")
        self.git("apply", "--check", "-", data=patch.stdout)
        self.git("apply", "--index", "-", data=patch.stdout)
        self.assertEqual(self.git("write-tree"), verified["last_result"]["tree"])
        return verified, self.revision("integrated", self.base)

    def bind(self, state, head, actor="peer", rc=0):
        return self.cli(*self.args("bind", state, "--head", head, "--evidence",
                                   "independent review on this commit", actor=actor), rc=rc)

    def gate(self, state, head, base=None, rc=0):
        return self.cli("gate", *PAIR, "--expect", state["version"], "--head", head,
                        "--base", base or self.base, rc=rc)


class Gate(GateFixture):
    def check_concurrent_hold(self, state, action, *options):
        other = (PAIR[0], "other")
        separate = self.register(pair=other)
        verify = runner.verified

        def verify_during_holds(*args):
            data = verify(*args)
            for pair, row in ((other, separate), (PAIR, state)):
                self.cli(*self.args("hold", row, "--evidence", "independent reassessment",
                                    actor="owner", pair=pair))
            return data

        args = parser().parse_args(["--state", str(self.state), action, *PAIR,
                                    "--expect", state["version"], *options])
        # Interleave fresh CLI transactions at the real verification boundary.
        with patch.object(runner, "verified", verify_during_holds):
            with self.assertRaisesRegex(ledger.Refused, "stale"):
                dispatch(args)
        self.assertEqual(self.cli("status", *PAIR)["phase"], "review_required")

    def test_bind_releases_lock_and_rejects_changed_version(self):
        verified, head = self.prepare()
        self.check_concurrent_hold(verified, "bind", "--by", "peer", "--head", head,
                                   "--evidence", "reviewed")

    def test_export_releases_lock_and_rejects_changed_version(self):
        verified, _ = self.prepare()
        self.check_concurrent_hold(verified, "export")

    def test_gate_releases_lock_and_rejects_changed_version(self):
        verified, head = self.prepare()
        self.check_concurrent_hold(self.bind(verified, head), "gate", "--base", self.base, "--head", head)

    def test_hold_revokes_reviewed_head_and_export(self):
        verified, head = self.prepare()
        bound = self.bind(verified, head)
        hold = self.cli(*self.args("hold", bound, "--evidence", "storage loss", actor="peer"))
        self.assertEqual(hold["phase"], "review_required")
        self.assertFalse(self.gate(bound, head, rc=2)["allowed"])
        self.assertFalse(self.gate(hold, head, rc=2)["allowed"])
        self.assertEqual(self.invoke("export", *PAIR, "--expect", hold["version"]).stdout, b"")
    def test_verified_patch_applies_and_binds_one_reviewed_commit(self):
        verified, head = self.prepare()
        same_tree = self.revision("different metadata", self.base)
        self.assertFalse(self.gate(verified, head, rc=2)["allowed"])
        self.bind(verified, head, actor="editor", rc=2)
        self.bind(verified, self.revision("wrong parent", head), rc=2)
        (self.repo / "green.json").write_text('{"allowed":true}')
        self.bind(verified, self.revision("tampered", self.base), rc=2)
        bound = self.bind(verified, head)
        self.assertTrue(self.gate(bound, head)["allowed"])
        self.assertFalse(self.gate(bound, head, base=head, rc=2)["allowed"])
        self.assertFalse(self.gate(bound, same_tree, rc=2)["allowed"])
        self.assertFalse(self.gate(verified, head, rc=2)["allowed"])
        self.bind(bound, same_tree, rc=2)
        revoked = self.cli(*self.args("finding", bound, "--id", "lost-save", "--evidence",
                                     "third required case still fails", actor="peer"))
        self.assertEqual(revoked["phase"], "evidence_required")
        self.assertFalse(self.gate(bound, head, rc=2)["allowed"])
        self.assertFalse(self.gate(revoked, head, rc=2)["allowed"])

    def test_github_payload_requires_right_project_revision_and_proof(self):
        verified, head = self.prepare()
        bound = self.bind(verified, head)
        payload = self.tmp / "event.json"
        args = ("gate", *PAIR, "--expect", bound["version"], "--github-event", payload)
        repo = dict(full_name=PAIR[0])
        pr = dict(state="open", head=dict(sha=head), base=dict(repo=repo, sha=self.base))

        def event(rc):
            payload.write_text(json.dumps(dict(repository=repo, pull_request=pr, allowed=True)))
            return self.cli(*args, rc=rc)["allowed"]

        self.assertTrue(event(0))
        pr["head"]["sha"] = self.base
        self.assertFalse(event(2))
        pr["head"]["sha"] = head
        repo["full_name"] = "other/app"
        self.assertFalse(event(2))
        repo["full_name"] = PAIR[0]
        pr["state"] = "closed"
        self.assertFalse(event(2))
        pr["state"] = "open"
        evidence = self.state / verified["last_result"]["id"]
        (evidence / "candidate.diff").write_text("forged")
        self.assertFalse(event(2))
        self.assertFalse(self.invoke("export", *PAIR, "--expect", bound["version"]).stdout)

    def test_tag_peeling_cannot_substitute_for_a_commit(self):
        verified, head = self.prepare()
        raw = f"object {head}\ntype commit\ntag fake\ntagger Fixture <x@example.invalid> 1 +0000\n\nx\n"
        tag = self.git("hash-object", "-t", "tag", "-w", "--stdin", data=raw.encode())
        self.assertEqual(self.git("cat-file", "-t", tag), "tag")
        self.bind(verified, tag, rc=2)


class Evidence(GateFixture):
    def trace_args(self, trace):
        failed = self.edit(self.register())
        diag = self.cli(*self.args("diagnose", failed, "--why", "same input"), rc=3)
        return self.args("evidence", diag, "--challenge", "check ordering", "--trace", trace)

    def test_fifo_trace_refused_without_waiting_for_a_writer(self):
        trace = self.tmp / "pipe"
        os.mkfifo(trace)
        args = self.trace_args(trace)
        try:
            result = subprocess.run([*CLI, *args], cwd=ROOT, env=self.env, capture_output=True, timeout=2)
        except subprocess.TimeoutExpired:
            self.fail("evidence blocked waiting for a FIFO writer")
        self.assertEqual(result.returncode, 2)
        self.assertIn("regular", json.loads(result.stdout)["error"])

    def test_trace_size_is_bounded_before_taking_the_write_lock(self):
        trace = self.tmp / "trace"
        args = self.trace_args(trace)
        trace.write_bytes(b"x" * 65537)
        with ledger.database(self.state, True):
            self.assertIn("64 KiB", self.cli(*args, rc=2)["error"])
        trace.write_bytes(b"x" * 65536)
        self.assertEqual(self.cli(*args)["phase"], "ready")

    def test_trace_must_be_a_regular_file_not_a_link(self):
        trace = self.tmp / "trace"
        args = self.trace_args(trace)
        source = self.tmp / "new"
        source.write_text("separate save after the duplicate")
        trace.symlink_to(source)
        self.cli(*args, rc=2)

    def test_reject_output_from_prior_diagnoses_and_rechecks(self):
        # Make each run's output distinct so the most recent hashes cannot mask reuse.
        check = self.tmp / "distinct.py"
        check.write_text("import os\nprint(os.getcwd())\n" + (FIX / "original.py").read_text())
        state = self.edit(self.register("--original", check), "good", rc=0)
        old = [self.state / state["last_result"]["id"] / "original.out"]
        for i in range(2):
            (self.repo / "parallel").write_text(str(i))
            base = self.revision("parallel", state["base"])
            state = self.cli(*self.args("recheck", state, "--base", base, actor="peer"))
            if i == 0:
                old.append(self.state / state["last_result"]["id"] / "_base-original.out")
        rejected = self.cli(*self.args("finding", state, "--id", "lost-save",
                                       "--evidence", "a lost edit", actor="peer"))
        diag = self.cli(*self.args("diagnose", rejected, "--why", "first reproduction"), rc=3)
        old.append(self.state / diag["diagnostic"]["id"] / "original.out")
        latest = self.cli(*self.args("diagnose", diag, "--why", "check reproducibility"), rc=3)
        trace = self.tmp / "trace"
        args = self.args("evidence", latest, "--trace", trace, "--challenge", "check ordering")
        for path in old:
            trace.write_bytes(path.read_bytes())
            self.assertIn("reuses", self.cli(*args, rc=2)["error"])
        trace.write_text("new observation of two concurrent writes")
        self.assertEqual(self.cli(*args)["phase"], "ready")

    def check_boundary(self, candidate, *, product=False):
        trace = self.tmp / "trace"
        trace.write_text("observation before the failure or review rejection")
        if product:
            failed = self.edit(candidate, "bad")
        else:
            failed = self.cli(*self.args("finding", candidate, "--id", "lost-save",
                                         "--evidence", "review found a lost edit", actor="peer"))
        self.assertEqual(failed["phase"], "evidence_required")
        fresh = self.tmp / "fresh"
        fresh.write_text("two edits shared a version during a concurrent save")
        # Neither additional review detail nor reproduction triggered this stop.
        detail = self.cli(*self.args("finding", failed, "--id", "ordering",
                                     "--evidence", "order also matters", actor="peer"))
        diag = self.cli(*self.args("diagnose", detail, "--why", "reproduce the failure"), rc=3)
        args = self.args("evidence", diag, "--challenge", "check the version order", "--trace")
        refused = self.cli(*args, trace, rc=2)
        self.assertIn("predates", refused["error"])
        self.assertEqual(self.cli("status", *PAIR)["version"], diag["version"])
        ready = self.cli(*args, fresh)
        self.assertEqual((ready["phase"], ready["failures"]), ("ready", 1))

    def test_trace_since_failed_product_check(self):
        self.check_boundary(self.register(), product=True)

    def test_trace_since_review_rejected_verified_change(self):
        self.check_boundary(self.edit(self.register(), "good", rc=0))

    def test_trace_since_review_rejected_bound_change(self):
        verified, head = self.prepare()
        self.check_boundary(self.bind(verified, head))

    def test_trace_since_review_rejected_rechecked_change(self):
        verified = self.edit(self.register(), "good", rc=0)
        (self.repo / "parallel").write_text("independent change")
        base = self.revision("parallel", self.base)
        replay = self.cli(*self.args("recheck", verified, "--base", base, actor="peer"))
        self.check_boundary(replay)
