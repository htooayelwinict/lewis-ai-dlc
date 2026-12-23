from dlc import ledger, progress
from tests.test_progress import Source, item, written


class Scheduling(Source):
    def step(self, name="a", **data):
        if self.current["tasks"][name].get("attempt"):
            data.setdefault("attempt", self.current["tasks"][name]["attempt"])
        self.update(dict(id=name, **data))
        return self.read()["tasks"][name]

    def test_boundaries_restart_pause_handoff_and_other_progress(self):
        self.enroll(item("a"), item("b"), item("c"))
        self.assertIsNone(self.read()["tasks"]["a"]["seconds"])
        row = self.step(intervals=[[0, 800], [500, 899]])
        self.assertEqual(row["seconds"], 899)
        self.assertNotIn("decision", row)
        self.assertEqual(self.step(intervals=[[700, 900]])["decision"], "direct_edit")
        self.step(owner="second")
        self.step(intervals=[], next="wire args")
        self.update(written("b"))
        self.assertEqual(self.step(intervals=[[5000, 5899]])["seconds"], 1799)
        row = self.step(seconds=1, blocker="need sdk schema")
        self.assertEqual((row["seconds"], row["state"], row["decision"]), (1800, "stalled", "switch"))
        self.assertEqual(progress.snapshot(self.read())["next"], "c")
        self.assertEqual(self.step(owner="third")["seconds"], 1800)
        with self.assertRaises(ledger.Refused):
            self.step(state="ready")
        row = self.step(resume={"evidence": "sdk example"}, next="wire formatter")
        self.assertEqual(row["seconds"], 1800)
        self.assertEqual(self.step(seconds=5)["state"], "in_progress")
        self.assertEqual(self.step(seconds=0, outcome="no_movement")["state"], "stalled")
        with self.assertRaises(ledger.Refused):
            self.step(resume={"evidence": "sdk example"}, next="wire formatter")
        self.step(resume={"approach": "adapter"}, next="connect adapter")
        row = self.step(milestone="handler", change="added adapter", ref={"diff": "d1"})
        self.assertEqual((row["seconds"], row["state"]), (0, "in_progress"))
        self.assertEqual(self.step(intervals=[[0, 800]])["seconds"], 0)

    def test_movement_and_failed_action_are_distinct(self):
        self.enroll(item("a"), item("b"))
        self.step(seconds=600)
        failure = dict(action="wire", inputs="v1", evidence="absent schema")
        self.step(failed=failure)
        row = self.step(propose=failure)
        self.assertEqual(row["decision"], "skip_repeat")
        self.assertEqual(row["seconds"], 600)
        self.assertEqual(self.step(propose=dict(failure, inputs="v2"))["decision"], "attempt")
        self.step(milestone="handler", change="wired", ref={"revision": "abc"})
        self.step(seconds=800)
        with self.assertRaises(ledger.Refused):
            self.step(milestone="handler", change="wired", ref={"revision": "abc"})
        self.assertEqual(self.read()["tasks"]["a"]["seconds"], 800)
        self.assertEqual(progress.snapshot(self.read())["written"], 0)

    def test_priority_unlock_then_nearest_closure(self):
        self.enroll(item("a", priority=5), item("b", priority=5), item("c", needs=["b"]),
                    item("d", milestones=["handler", "cli", "tests"]))
        self.assertEqual(progress.snapshot(self.read())["next"], "b")
        self.step("a", milestone="handler", change="save", ref={"diff": "a"})
        self.step("d", milestone="handler", change="save", ref={"diff": "d"})
        self.assertEqual(progress.snapshot(self.read())["next"], "a")
        self.update(written("a"))
        self.assertEqual(progress.snapshot(self.read())["next"], "b")

    def test_highest_threshold_and_no_ready_work(self):
        self.enroll(item("a"))
        row = self.step(seconds=2500, blocker="format")
        self.assertEqual(row["decision"], "switch")
        self.assertIsNone(progress.snapshot(self.read())["next"])
        self.assertEqual(self.step(owner="new")["state"], "stalled")
        with self.assertRaises(ledger.Refused):
            self.step(seconds=-1)

    def test_failed_repeat_survives_logging_and_timer_survives_revision(self):
        self.enroll(item("a"), item("b"))
        signature = dict(action="wire", inputs="missing", evidence="no schema")
        self.step(seconds=900, failed=signature)
        self.step(propose=signature)
        self.step(owner="bob")
        revised = dict(revision="r2", tasks=[item("a"), item("b")], exclusions=[])
        self.update(dict(scope=revised, approval="owner", reason="schedule"))
        row = self.read()["tasks"]["a"]
        self.assertEqual(row["seconds"], 900)
        self.assertEqual(row["decision"], "skip_repeat")
        self.assertEqual(progress.snapshot(self.read())["next"], "b")

    def test_r7_timer_cannot_revive_a_skipped_action(self):
        self.enroll(item("a", priority=10), item("b"))
        action = dict(action="map field", inputs="v1", evidence="unknown format")
        self.step(seconds=900, failed=action)
        self.step(propose=action)
        for update in (dict(intervals=[]), dict(seconds=0), dict(seconds=1),
                       dict(owner="new", next="map field")):
            self.assertEqual(self.step(**update)["decision"], "skip_repeat")
            self.assertEqual(progress.snapshot(self.read())["next"], "b")
        self.assertEqual(self.step(propose=dict(action, evidence="new field"))["decision"], "attempt")

    def test_r8_resume_permits_one_proposal_and_success(self):
        self.enroll(item("a"))
        self.step(seconds=1800, blocker="schema")
        self.step(resume={"approach": "use adapter"}, next="map field")
        action = dict(action="map field", inputs="v2", evidence="adapter")
        row = self.step(propose=action)
        self.assertEqual((row["decision"], row["state"], row["seconds"]), ("attempt", "in_progress", 1800))
        with self.assertRaises(ledger.Refused):
            self.step(propose=dict(action, action="other"))
        row = self.step(milestone="handler", change="mapped field", ref={"diff": "d2"})
        self.assertEqual((row["state"], row["seconds"]), ("in_progress", 0))
        self.assertNotIn("retry", row)

    def test_r8_resume_failure_spends_the_allowance(self):
        self.enroll(item("a"))
        self.step(seconds=1800, blocker="schema")
        self.step(resume={"evidence": "new field"}, next="map field")
        action = dict(action="map field", inputs="v2", evidence="new field")
        self.assertEqual(self.step(propose=action)["state"], "in_progress")
        row = self.step(seconds=5, failed=action)
        self.assertEqual((row["state"], row["seconds"]), ("stalled", 1805))
        with self.assertRaises(ledger.Refused):
            self.step(propose=action)

    def test_r9_distinct_parts_can_share_a_symbol(self):
        self.enroll(item("a"))
        ref = dict(file="drafts.py", symbol="save")
        self.step(milestone="handler", change="map field", ref=ref)
        self.step(seconds=1799)
        with self.assertRaises(ledger.Refused):
            self.step(milestone="cli", change="map field", ref=ref)
        before = self.current["version"]
        data = dict(id="a", milestone="cli", change="connect args", ref=ref)
        self.update(data, "cli1")
        self.assertEqual(self.read()["tasks"]["a"]["seconds"], 0)
        self.step(seconds=1)
        replay = progress.change(self.state, self.current["project"], "update", "cli1", before, data)
        self.assertEqual(replay["tasks"]["a"]["seconds"], 1)
        with self.assertRaises(ledger.Refused):
            self.update(dict(data, change="repeat args"))
        self.assertEqual(progress.snapshot(self.read())["written"], 0)

    def test_a_handoff_is_not_an_outcome(self):
        self.enroll(item("a"), item("b"))
        self.step(seconds=1800, blocker="schema")
        self.update(dict(id="a", resume={"approach": "adapter"}, next="parse"), "edit1")
        action = dict(action="parse", inputs="v2", evidence="sample")
        # Omit the legacy field only when exercising the pre-attempt record.
        attempt = self.read()["tasks"]["a"].get("attempt")
        fields = dict(attempt=attempt) if attempt else {}
        self.step(propose=action, **fields)
        row = self.step(owner="bob", intervals=[], **fields)
        self.assertEqual((row["state"], row.get("proposal")), ("in_progress", action))
        self.assertEqual(attempt, "edit1")
        self.assertEqual(self.step(seconds=2, **fields)["seconds"], 1802)
        self.assertEqual(self.step(seconds=0, **fields)["state"], "in_progress")
        with self.assertRaises(ledger.Refused):
            self.update(dict(id="a", attempt="obsolete", failed=action))
        before = self.current["version"]
        outcome = dict(id="a", seconds=0, failed=action, **fields)
        receipt = self.update(outcome, "result")["receipt"]
        self.step("b", seconds=5)
        replay = progress.change(self.state, self.current["project"], "update", "result", before, outcome)
        self.assertEqual(receipt, replay["receipt"])
        self.assertEqual(self.read()["version"], self.current["version"])
        row = self.read()["tasks"]["a"]
        self.assertEqual((row["state"], row["seconds"], row["failures"]), ("stalled", 1802, [action]))
        with self.assertRaises(ledger.Refused):
            self.update(outcome, "result2")

    def test_c_no_suppressed_work_is_selected(self):
        from tests.support import PAIR
        self.enroll(item("a", priority=9))
        action = dict(action="wire SDK", inputs="v1", evidence="no credentials")
        self.step(seconds=900, failed=action)
        self.step(propose=action)
        for reader in ("progress", "next"):
            result = self.cli(reader, PAIR[0])
            self.assertIsNone(result["next"])
            self.assertIn("change approach or provide new evidence", result["action"])
            self.assertIn("a", result["suppressed"])
        self.step(propose=dict(action, action="connect SDK"))
        self.assertIsNone(progress.snapshot(self.read())["next"])
        revised = dict(revision="r2", tasks=[item("a", priority=9), item("b")], exclusions=[])
        self.update(dict(scope=revised, approval="owner", reason="add independent work"))
        self.assertEqual(self.cli("progress", PAIR[0]), self.cli("next", PAIR[0]))
        self.assertEqual(progress.snapshot(self.read())["next"], "b")
        self.assertEqual(self.read()["tasks"]["a"]["seconds"], 900)
        self.step(propose=dict(action, approach="use local schema"))
        self.assertEqual(progress.snapshot(self.read())["next"], "a")

    def test_a_legacy_pending_outcome_must_be_recovered(self):
        self.enroll(item("a"), item("b"))
        self.step(seconds=1800, blocker="unknown")
        with ledger.database(self.state, True) as db:
            old = progress.load(db, self.current["project"])
            old["tasks"]["a"].update(state="in_progress", retry=True, decision="attempt")
            progress.save(db, old)
        self.current = self.read()
        view = progress.snapshot(self.current)
        self.assertEqual(view["next"], "b")
        self.assertEqual(view["tasks"]["a"]["awaiting"], "outcome unknown")
        with self.assertRaises(ledger.Refused):
            self.step(propose=dict(action="try again", inputs="v2", evidence="sample"))
        self.assertEqual(self.step(outcome="no_movement")["state"], "stalled")

    def test_bounded_c_ordinary_alternative_survives_handoff(self):
        from tests.support import PAIR
        self.enroll(item("a", next="old edit"))
        action = dict(action="old edit", inputs="v1", evidence="missing schema")
        self.step(seconds=900, failed=action)
        self.step(propose=action)
        self.assertIsNone(self.cli("progress", PAIR[0])["next"])
        new = dict(action, action="use adapter", approach="map locally")
        version = self.current["version"]
        data = dict(id="a", propose=new)
        receipt = self.update(data, "alternative")["receipt"]
        self.step(owner="bob", intervals=[])
        replay = progress.change(self.state, PAIR[0], "update", "alternative", version, data)
        self.assertEqual(replay["receipt"], receipt)
        view = self.cli("progress", PAIR[0])
        self.assertEqual(view, self.cli("next", PAIR[0]))
        self.assertEqual(view["action"], "use adapter")
        row = view["tasks"]["a"]
        self.assertEqual((row["proposal"], row["owner"], row["seconds"], view["written"]),
                         (new, "bob", 900, 0))
        with self.assertRaises(ledger.Refused):
            self.step(propose=dict(new, inputs="v3"))
        self.step(failed=new)
        self.assertIsNone(self.cli("next", PAIR[0])["next"])
        self.step(propose=dict(new, inputs="v3", action="read schema"))
        self.assertEqual(self.cli("next", PAIR[0])["action"], "read schema")
        self.step(seconds=900, blocker="schema")
        self.step(resume={"approach": "new adapter"}, next="edit")
        self.assertNotIn("proposal", self.read()["tasks"]["a"])
