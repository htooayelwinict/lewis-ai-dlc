import json

from dlc import ledger, progress
from tests.support import PAIR, Sandbox


def item(name, **changes):
    row = dict(id=name, owner="alice", priority=1, paths=["drafts.py"], tests=["test.py"],
               wiring="connect save", needs=[], milestones=["handler", "cli"],
               check="save once", next="implement save")
    return dict(row, **changes)


def plan(*rows):
    return dict(revision="r1", tasks=list(rows), exclusions=[])


class Source(Sandbox):
    def enroll(self, *rows):
        self.current = progress.change(self.state, PAIR[0], "enroll", "first", None,
                                       plan(*rows), self.repo)
        return self.current

    def update(self, data, event=None):
        self.current = progress.change(self.state, PAIR[0], "update", event or self.current["version"],
                                       self.current["version"], data)
        return self.current

    def read(self):
        with ledger.database(self.state) as db:
            return progress.load(db, PAIR[0])


class Records(Source):
    def test_v15_store_restart_conflict_and_lost_reply(self):
        before = self.register("--tokens", "100")
        self.assertIsNone(self.read())
        old = self.enroll(item("a"))
        edit = dict(id="a", owner="bob", next="wire cli")
        new = self.update(edit, "handoff")
        self.assertEqual(self.read()["tasks"]["a"]["owner"], "bob")
        self.assertEqual(progress.change(self.state, PAIR[0], "update", "handoff",
                                         old["version"], edit), new)
        for event in ("other", "handoff"):
            with self.assertRaises(ledger.Refused):
                progress.change(self.state, PAIR[0], "update", event, old["version"],
                                dict(edit, owner="other"))
        self.assertEqual(self.cli("status", *PAIR), before)

    def test_bad_graph_rolls_back(self):
        for rows in ([item("a"), item("a")], [item("a", needs=["b"])],
                     [item("a", needs=["b"]), item("b", needs=["a"])]):
            with self.assertRaises(ledger.Refused):
                self.enroll(*rows)
        self.assertIsNone(self.read())

    def test_scope_keeps_history_and_records_approval(self):
        self.enroll(item("a"), item("b"))
        revised = dict(plan(item("a"), item("b")), revision="r2", exclusions=["b"])
        with self.assertRaises(ledger.Refused):
            self.update(dict(scope=revised))
        self.update(dict(scope=revised, approval="owner 12", reason="later release"))
        change = self.read()["changes"][-1]
        self.assertEqual((change["old"], change["new"], change["reason"]), (2, 1, "later release"))


def written(name):
    return dict(id=name, state="written", paths=["drafts.py"], tests=["test.py"],
                wiring="connect save", shared=True, change="wired save and tests",
                ref={"file": "drafts.py", "symbol": "save"})


class Counts(Source):
    def test_mixed_and_reopened(self):
        self.enroll(*(item(f"a{i}") for i in range(21)))
        for i in range(14):
            self.update(written(f"a{i}"))
        self.update(dict(id="a14", state="in_progress"))
        self.update(dict(id="a15", seconds=1800, blocker="format missing"))
        self.update(dict(id="a16", state="blocked", blocker="needs schema"))
        view = progress.snapshot(self.read())
        self.assertEqual(view["summary"], "14/21 written (67%)")
        self.assertEqual(view["counts"], dict(written=14, ready=4, stalled=1, blocked=1,
                                               in_progress=1, parked=0, unknown=0))
        self.assertEqual(view["last"], "a13")
        for reader in ("next", "progress"):
            self.assertEqual(self.cli(reader, PAIR[0])["summary"], "14/21 written (67%)")
        self.update(dict(id="a2", state="ready", reason="missing integration"))
        self.assertEqual(progress.snapshot(self.read())["summary"], "13/21 written (62%)")

    def test_no_inferred_credit(self):
        self.enroll(item("a"), item("b", needs=["a"]))
        for extra in (dict(shared=False), dict(tests=[]), dict(paths=[]), dict(wiring="stub"),
                      dict(ref={"file": "drafts.py"}), dict(change="")):
            with self.assertRaises(ledger.Refused):
                self.update(dict(written("a"), **extra))
        self.assertEqual(progress.snapshot(self.read())["counts"]["blocked"], 1)
        self.update(written("a"))
        self.assertEqual(progress.snapshot(self.read())["unlocked"], ["b"])

    def test_unknown_zero_and_exclusions(self):
        self.enroll()
        self.assertIsNone(progress.snapshot(self.read())["percent"])
        spec = dict(plan(item("legacy", unknown=True), item("a")), revision="r2")
        self.update(dict(scope=spec, approval="owner", reason="inventory"))
        self.update(written("a"))
        view = progress.snapshot(self.read())
        self.assertIsNone(view["percent"])
        self.assertEqual(view["counts"]["unknown"], 1)
        self.update(dict(scope=dict(spec, revision="r3", exclusions=["legacy"]),
                         approval="owner", reason="defer legacy"))
        self.assertEqual(progress.snapshot(self.read())["summary"], "1/1 written (100%)")


class Interface(Source):
    def send(self, operation, data, event, *extra, rc=0):
        path = self.tmp / "edit.json"
        path.write_text(json.dumps(data))
        return self.cli("source", operation, PAIR[0], "--event", event, "--file", path, *extra, rc=rc)

    def test_coding_views_share_one_revision_before_tools(self):
        first = self.send("enroll", plan(item("a")), "first", "--repo", self.repo)
        self.assertEqual(self.cli("progress", PAIR[0]), self.cli("next", PAIR[0]))
        self.send("assemble", {"candidate": "trial"}, "early", "--expect", first["version"], rc=2)
        self.send("update", written("a"), "done", "--expect", first["version"])
        (self.repo / "test.py").write_text("pass")
        view = self.cli("progress", PAIR[0])
        result = self.send("assemble", {"candidate": "trial"}, "assembled", "--expect", view["version"])
        self.assertEqual(result["verification"], "blocked")
        self.assertEqual(result["summary"], "1/1 written (100%)")
        self.assertFalse(result["complete"])

    def test_exception_requires_shared_blocker_and_one_supervised_invocation(self):
        case = self.register()
        self.enroll(item("a"), item("b"))
        exception = dict(prerequisite=dict(dependency="schema", evidence="missing format",
                                           authorization="owner decision", correction="deduplicate",
                                           behavior=PAIR[1], check="original and preservation"))
        self.update(dict(id="a", state="blocked", blocker="format", dependency="schema"))
        with self.assertRaises(ledger.Refused):
            self.update(exception)
        self.edit(case, "good", rc=2)
        self.assertFalse(self.marker.exists())
        self.update(dict(id="b", state="blocked", blocker="format", dependency="schema"))
        self.update(exception)
        self.cli("task", PAIR[0], "flow", rc=2)
        self.cli(*self.args("diagnose", case, "--why", "routine"), rc=2)
        self.assertEqual(self.edit(case, "good", why="deduplicate", actor="owner", rc=0)["phase"],
                         "verified")
        self.edit(case, "good", why="deduplicate", actor="owner", rc=2)
        self.assertEqual(self.marker.read_text(), "good\n")
        self.assertIn("attempt", self.read()["exceptions"][0])
        self.assertEqual(self.cli("progress", PAIR[0])["phase"], "coding")

    def test_enrollment_cannot_cross_registration_baseline(self):
        from unittest.mock import patch
        from dlc import runner
        from dlc.__main__ import parser
        from tests.support import FIX
        original = runner.verify

        def during_registration(*args, **kwargs):
            with self.assertRaises(ledger.Refused):
                self.enroll(item("a"))
            return original(*args, **kwargs)

        args = parser().parse_args(["register", *PAIR, "--repo", str(self.repo), "--owner", "owner",
                                    "--reviewer", "peer", "--original", str(FIX / "original.py"),
                                    "--preserve", f"edits={FIX / 'preserve.py'}"])
        with patch.object(runner, "verify", during_registration):
            runner.register(self.state, PAIR, args)
        self.enroll(item("a"))

    def test_r4_enrollment_respects_existing_case_repository(self):
        case = self.register()
        other = self.tmp / "other"
        other.mkdir()
        with self.assertRaises(ledger.Refused):
            progress.change(self.state, PAIR[0], "enroll", "first", None, plan(item("a")), other)
        self.assertIsNone(self.read())
        self.assertEqual(self.edit(case, "good", rc=0)["phase"], "verified")
        self.assertEqual(self.enroll(item("a"))["repo"], str(self.repo))

    def test_r5_reopened_scope_shows_new_edit_and_preserves_handoff(self):
        self.enroll(item("a", priority=5), item("b"))
        self.update(dict(id="a", owner="bob"))
        self.update(written("a"))
        self.update(dict(id="b", seconds=899, owner="sam", next="keep this edit"))
        revised = plan(item("a", priority=5, wiring="connect upload", next="map upload"), item("b"))
        self.update(dict(scope=dict(revised, revision="r2"), reason="new contract", approval="owner"))
        for reader in ("progress", "next"):
            view = self.cli(reader, PAIR[0])
            self.assertEqual((view["next"], view["action"]), ("a", "map upload"))
            self.assertEqual(view["tasks"]["a"]["owner"], "bob")
            b = view["tasks"]["b"]
            self.assertEqual((b["owner"], b["next"], b["seconds"]), ("sam", "keep this edit", 899))

    def test_r6_explicit_shared_prerequisite_survives_stall(self):
        case = self.register()
        self.enroll(item("a"), item("b"))
        grant = dict(prerequisite=dict(dependency="schema", evidence="missing format",
                                       authorization="owner decision", correction="deduplicate",
                                       behavior=PAIR[1], check="original and preservation"))
        self.update(dict(id="a", state="blocked", blocker="format", dependency="schema"))
        self.update(dict(id="a", seconds=1800))
        with self.assertRaises(ledger.Refused):
            self.update(grant)
        self.update(dict(id="b", state="blocked", dependency="schema", blocker="format", seconds=1800))
        self.update(grant)
        self.assertEqual(self.edit(case, "good", why="deduplicate", actor="owner", rc=0)["phase"], "verified")
        self.assertEqual(self.marker.read_text(), "good\n")
        self.assertEqual(self.read()["tasks"]["a"]["seconds"], 1800)

    def test_r6_unrelated_stall_cannot_qualify(self):
        self.register()
        self.enroll(item("a"), item("b"))
        self.update(dict(id="a", state="blocked", blocker="format", dependency="schema"))
        self.update(dict(id="b", seconds=1800, blocker="schema"))
        with self.assertRaises(ledger.Refused):
            self.update(dict(prerequisite=dict(dependency="schema", evidence="missing format",
                                               authorization="owner decision", correction="deduplicate",
                                               behavior=PAIR[1], check="original and preservation")))

    def test_b_resume_replaces_grant_evidence_without_a_state(self):
        case = self.register()
        self.enroll(item("a"), item("b"))
        grant = dict(prerequisite=dict(dependency="schema", evidence="format missing",
                                       authorization="owner decision", correction="deduplicate",
                                       behavior=PAIR[1], check="original and preservation"))
        for name in ("a", "b"):
            self.update(dict(id=name, state="blocked", blocker="format", dependency="schema", seconds=1800))
        self.update(grant)
        self.update(dict(id="a", resume={"approach": "adapter"}, next="wire"), "attempt1")
        self.edit(case, "good", why="deduplicate", actor="owner", rc=2)
        failed = dict(id="a", seconds=0, failed=dict(action="wire", inputs="v1", evidence="denied"),
                      blocker="authorization required", dependency="authorization")
        if self.read()["tasks"]["a"].get("attempt"):
            failed["attempt"] = "attempt1"
        self.update(failed)
        with self.assertRaises(ledger.Refused):
            self.update(grant)
        a = self.cli("next", PAIR[0])
        self.assertEqual(a, self.cli("progress", PAIR[0]))
        self.assertEqual(a["tasks"]["a"]["dependency"], "authorization")
        self.assertEqual(a["blockers"]["a"], "authorization required")
        self.update(dict(id="a", resume={"evidence": "schema clarification"}, next="wire"), "attempt2")
        self.update(dict(id="a", attempt="attempt2", outcome="no_movement", seconds=0))
        with self.assertRaises(ledger.Refused):
            self.update(grant)
        self.assertFalse(self.marker.exists())

    def test_bounded_b_ordinary_failure_needs_fresh_evidence(self):
        case = self.register()
        self.enroll(item("a"), item("b"))
        grant = dict(prerequisite=dict(dependency="schema", evidence="format missing",
                                       authorization="owner decision", correction="deduplicate",
                                       behavior=PAIR[1], check="original and preservation"))
        for name in ("a", "b"):
            self.update(dict(id=name, state="blocked", dependency="schema", blocker="missing format"))
        failed = dict(action="adapt", inputs="v1", evidence="unsuccessful")
        self.update(dict(id="a", seconds=1800, failed=failed))
        try:
            self.update(grant)
        except ledger.Refused:
            self.edit(case, "good", why="deduplicate", actor="owner", rc=2)
        else:
            self.edit(case, "good", why="deduplicate", actor="owner", rc=0)
        self.assertFalse(self.marker.exists(), "ordinary failure reused stale blocker to launch repair")
        view = self.cli("progress", PAIR[0])
        self.assertEqual(view, self.cli("next", PAIR[0]))
        self.assertNotIn("dependency", view["tasks"]["a"])
        self.assertEqual(view["tasks"]["a"]["seconds"], 1800)
        self.update(dict(id="a", resume={"evidence": "fresh trace"}, next="map"), "try1")
        self.update(dict(id="a", attempt="try1", outcome="no_movement",
                         blocker="missing format", dependency="schema"))
        self.update(grant)
        self.edit(case, "good", why="deduplicate", actor="owner", rc=0)
        self.edit(case, "good", why="deduplicate", actor="owner", rc=2)
        self.assertEqual(self.marker.read_text(), "good\n")
