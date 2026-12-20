from tests.support import FIX, PAIR
from tests.test_gate import GateFixture


class Recheck(GateFixture):
    def recheck(self, state, base, actor="peer", rc=0):
        return self.cli(*self.args("recheck", state, "--base", base, actor=actor), rc=rc)

    def test_new_base_requires_same_patch_and_fresh_binding_without_editor(self):
        failed = self.edit(self.register(), "bad")
        verified = self.edit(self.fresh(failed), "good", rc=0)
        patch = self.invoke("export", *PAIR, "--expect", verified["version"]).stdout
        self.git("apply", "--index", "-", data=patch)
        old_head = self.revision("old head", self.base)
        bound = self.bind(verified, old_head)
        (self.repo / "drafts.py").write_bytes((FIX / "drafts.py").read_bytes())
        (self.repo / "parallel").write_text("independent change")
        new_base = self.revision("parallel", self.base)
        self.recheck(bound, new_base, "owner", rc=2)
        self.recheck(verified, new_base, rc=2)
        replay = self.recheck(bound, new_base)
        self.assertEqual(replay["phase"], "verified")
        self.assertEqual(replay["base"], new_base)
        self.assertEqual(replay["failures"], 1)
        self.assertLess(replay["wall_ms_left"], bound["wall_ms_left"])
        self.assertEqual(replay["tokens_left"], bound["tokens_left"])
        self.assertEqual(replay["last_result"]["baseline"], {"original": "fail", "edits": "pass"})
        self.assertEqual(replay["last_result"]["checks"], {"original": "pass", "edits": "pass"})
        self.assertEqual(self.invoke("export", *PAIR, "--expect", replay["version"]).stdout, patch)
        self.assertFalse(self.gate(bound, old_head, rc=2)["allowed"])
        self.git("apply", "--index", "-", data=patch)
        new_head = self.revision("new head", new_base)
        self.assertFalse(self.gate(replay, new_head, new_base, rc=2)["allowed"])
        rebound = self.bind(replay, new_head)
        self.assertTrue(self.gate(rebound, new_head, new_base)["allowed"])
        self.edit(rebound, rc=2)
        self.assertEqual(self.marker.read_text().splitlines(), ["bad", "good"])
        history = self.cli("history", *PAIR)["events"]
        self.assertIn(old_head, [e.get("head") for e in history])

    def test_changed_baseline_invalidates_prior_result(self):
        good, head = self.prepare()
        result = self.recheck(good, head, rc=1)
        self.assertIn("baseline", result["reason"])
        self.assertEqual(result["phase"], "terminal")
        self.assertEqual(result["failures"], 0)
        self.edit(result, rc=2)

    def test_patch_conflict_hands_off_without_new_coding_permission(self):
        good, head = self.prepare()
        new = (FIX / "drafts.py").read_text().replace("    rows", "    # alternate\n    rows")
        (self.repo / "drafts.py").write_text(new)
        base = self.revision("conflict", self.base)
        result = self.recheck(self.bind(good, head), base, rc=1)
        self.assertEqual(result["phase"], "terminal")
        self.assertIn("apply", result["reason"])
        self.assertFalse(self.gate(result, head, rc=2)["allowed"])
        self.assertFalse(self.invoke("export", *PAIR, "--expect", result["version"]).stdout)
        self.recheck(result, base, rc=2)

    def test_unrelated_base_cannot_be_blessed(self):
        good = self.edit(self.register(), "good", rc=0)
        unrelated = self.revision("other root")
        blocked = self.recheck(good, unrelated, rc=1)
        self.assertEqual(blocked["phase"], "terminal")
        self.assertIn("descendant", blocked["reason"])
