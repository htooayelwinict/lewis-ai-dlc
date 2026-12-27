import json

from tests.support import PAIR, PY, Sandbox


class Recovery(Sandbox):
    def stopped(self, *extra):
        first = self.edit(self.register(*extra))
        return self.edit(self.fresh(first), why="check for a retry flag")

    def delegated(self):
        return self.stopped("--feature-path", "drafts.py", "--approval", "plan 7")

    def review(self, state, actor="peer", rc=0, **changes):
        proposal = dict(blockers=["duplicate delivery", "edits share a draft"],
                        assumption="time identifies retries", cause="missing revision identity",
                        options=["compare revisions", "persist delivery receipts"],
                        selected="compare revisions", rationale="revision persists and needs no migration",
                        prevention="replay two deliveries and one edit")
        path = self.tmp / "proposal.json"
        path.write_text(json.dumps(dict(proposal, **changes)))
        return self.cli(*self.args("review", state, "--feature", path,
                                   "--evidence", "both revisions arrived at once", actor=actor), rc=rc)

    def test_independent_feature_decision_after_two_failures(self):
        stopped = self.delegated()
        self.assertEqual(stopped["phase"], "review_required")
        self.review(stopped, actor="editor", rc=2)
        self.review(stopped, options=["same", " same "], rc=2)
        self.review(stopped, selected="unreviewed", rc=2)
        ready = self.review(stopped)
        self.review(stopped, rc=2)
        self.assertEqual(ready["phase"], "redesign_ready")
        self.assertEqual(ready["recovery"]["selected"], "compare revisions")
        self.assertEqual(ready["failures"], 2)
        self.edit(ready, "good", why="persist delivery receipts", rc=2)
        passed = self.edit(ready, "good", why="compare revisions", rc=0)
        self.assertEqual(passed["phase"], "verified")
        self.assertTrue(passed["last_result"]["redesign"])
        self.edit(passed, rc=2)
        history = self.cli("history", *PAIR)["events"]
        self.assertEqual(next(e for e in history if e["event"] == "review")["approval"], "plan 7")

    def test_outside_feature_scope_ends_replacement(self):
        ready = self.review(self.delegated())
        command = [PY, "-c", "open('other.py', 'w').write('out of scope')"]
        result = self.edit(ready, why="compare revisions", command=command)
        self.assertEqual(result["phase"], "terminal")
        self.assertIn("outside", result["incident"]["error"])
        self.edit(result, rc=2)

    def test_legacy_requires_owner(self):
        self.register("--feature-path", "drafts.py", rc=2)
        self.register("--feature-path", ".", "--approval", "plan", rc=2)
        self.review(self.stopped(), rc=2)

    def test_repeated_diagnostic_question_is_suppressed(self):
        failed = self.edit(self.register())
        def diagnose(state, question, rc):
            return self.cli(*self.args("diagnose", state, "--why", question), rc=rc)

        first = diagnose(failed, "repeat original", 3)
        diagnose(first, "repeat original", 2)
        diagnose(first, "check preservation", 3)

    def test_hold_revokes_advance_approval(self):
        ready = self.review(self.delegated())
        held = self.cli(*self.args("hold", ready, "--evidence", "new risk", actor="owner"))
        self.review(held, rc=2)
        reviewed = self.cli(*self.args("review", held, "--structural", "shared state",
                                       "--evidence", "conflicting writes", actor="peer"))
        self.assertEqual(reviewed["phase"], "authority_required")
