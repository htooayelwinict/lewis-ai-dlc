import json

from tests.support import PAIR, Sandbox


class Tracking(Sandbox):
    def test_ignored_deliverable_explicitly_logged(self):
        (self.repo / ".gitignore").write_text("built.js\n")
        self.journal("start", "--repo", self.repo)
        output = self.repo / "built.js"
        output.write_text("one")
        self.append("bundle", dict(kind="change", task="T04", paths=["built.js"], symbols=[],
                                    change="produce bundle", why="ship", check="pending"))
        self.assertTrue(self.journal("check")["complete"])
        output.write_text("two")
        self.assertEqual(self.journal("check", rc=1)["missing"], ["built.js"])

    def test_unrelated_nested_repository(self):
        self.git("init", "--quiet", "vendor")
        self.journal("start", "--repo", self.repo, "--include", "drafts.py")
        self.assertTrue(self.journal("check")["complete"])

    def journal(self, operation, *args, rc=0):
        return self.cli("journal", operation, PAIR[0], *args, rc=rc)

    def append(self, event, entry, rc=0):
        path = self.tmp / "entry.json"
        path.write_text(json.dumps(entry))
        return self.journal("append", "--by", "primary", "--event", event, "--file", path, rc=rc)

    def test_dirty_baseline_staging_reedit_reversal_and_history(self):
        draft = self.repo / "drafts.py"
        draft.write_text("owner edit")
        self.journal("start", "--repo", self.repo, "--exclude", "dist")
        self.assertEqual(self.journal("check")["missing"], [])
        (self.repo / "dist").mkdir()
        (self.repo / "dist/log").touch()
        draft.write_text("first")
        entry = dict(kind="change", task="T04", paths=["drafts.py"], symbols=["save"],
                     change="fix retry", why="duplicate write", check="pending")
        self.assertEqual(self.journal("check", rc=1)["missing"], ["drafts.py"])
        first = self.append("edit1", entry)
        self.git("add", "drafts.py")
        self.assertTrue(self.journal("check")["complete"])
        draft.write_text("second")
        self.assertEqual(first, self.append("edit1", entry))
        self.append("edit1", dict(entry, why="changed"), rc=2)
        self.assertEqual(self.journal("check", rc=1)["missing"], ["drafts.py"])
        self.append("edit2", dict(entry, change="handle edits"))
        draft.write_text("first")
        self.journal("check", rc=1)
        self.append("undo", dict(entry, change="revert edit2", reverses="edit2"))
        self.append("verify", dict(kind="result", change="edit1", result="passed", evidence="run 31"))
        self.append("learn", dict(kind="lesson", change="edit1", lesson="pin revision",
                                  applies="draft retries", evidence="verify"))
        self.assertTrue(self.journal("check")["complete"])
        report = self.invoke("journal", "show", PAIR[0], "--markdown")
        self.assertEqual(report.returncode, 0, report.stderr)
        self.assertIn(b"pin revision", report.stdout)
        self.assertIn(b"revert edit2", report.stdout)
        self.assertEqual(len(self.journal("show")["entries"]), 5)

    def test_scoped_rename_and_untracked(self):
        self.journal("start", "--repo", self.repo, "--include", "drafts.py", "--include", "src")
        self.journal("start", "--repo", self.repo, rc=2)
        (self.repo / "src").mkdir()
        (self.repo / "notes").touch()
        self.git("mv", "drafts.py", "src/new.py")
        (self.repo / "src/test.py").touch()
        paths = ["drafts.py", "src/new.py", "src/test.py"]
        self.assertEqual(self.journal("check", rc=1)["missing"], paths)
        self.append("move", dict(kind="change", task="T01", paths=paths, symbols=["save"],
                                 change="rename with tests", why="move", check="deferred"))
        self.assertTrue(self.journal("check")["complete"])
        self.append("lost", dict(kind="result", change="other", result="passed", evidence="x"), rc=2)
        self.assertEqual(len(self.journal("show")["entries"]), 1)

    def test_stage_normalized_line_endings_then_change_raw_bytes(self):
        (self.repo / ".gitattributes").write_text("*.py text eol=lf\n")
        self.journal("start", "--repo", self.repo)
        path = self.repo / "drafts.py"
        path.write_bytes(b"edit\r\n")
        self.append("edit", dict(kind="change", task="T04", paths=["drafts.py"], symbols=[],
                                 change="edit", why="normalize", check="pending"))
        self.git("add", "drafts.py")
        self.assertTrue(self.journal("check")["complete"])
        path.write_bytes(b"edit\n")
        self.assertEqual(self.journal("check", rc=1)["missing"], ["drafts.py"])
