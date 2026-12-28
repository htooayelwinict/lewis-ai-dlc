import json
from pathlib import Path

from tests.support import PAIR, Sandbox


class ProjectSetup(Sandbox):
    def test_global_install_is_idempotent_and_preserves_rules(self):
        codex = self.tmp / ".codex/AGENTS.md"
        codex.parent.mkdir()
        codex.write_text("preserve me")
        self.cli("setup", "--global", "--check", rc=1)
        self.cli("setup", "--global")
        for file in (codex, self.tmp / ".claude/CLAUDE.md"):
            self.assertIn("dlc setup --repo", file.read_text())
        self.assertTrue(codex.read_text().startswith("preserve me"))
        self.assertEqual(self.cli("setup", "--global")["updated"], [])
        self.assertTrue(self.cli("setup", "--global", "--check")["ready"])

    def setup_project(self, *args, rc=0):
        return self.cli("setup", "--repo", self.repo, *args, rc=rc)

    def test_first_task_and_resume_without_controller(self):
        self.env.pop("DLC_STATE")
        self.setup_project("--check", rc=1)
        self.assertFalse((self.repo / "AGENTS.md").exists())
        result = self.setup_project()
        self.assertEqual(set(result["records"]), {"plan", "changes", "progress", "blockers", "learnings"})
        for name in ("AGENTS.md", "CLAUDE.md"):
            body = (self.repo / name).read_text()
            self.assertEqual(body.count("<!-- LEWIS-AI-DLC:START -->"), 1)
            self.assertIn("progress", body)
        log = Path(result["records"]["changes"])
        self.assertFalse(log.is_relative_to(self.repo))
        log.write_text("earlier changes")
        self.assertEqual(self.setup_project()["updated"], [])
        self.assertEqual(log.read_text(), "earlier changes")
        self.assertTrue(self.setup_project("--check")["ready"])
        log.unlink()
        self.setup_project("--check", rc=1)
        self.setup_project(rc=2)

    def test_preserve_custom_files_and_existing_project_rules(self):
        (self.repo / "docs").mkdir()
        plan = self.repo / "docs/plan.md"
        plan.write_text("prior work")
        log = self.repo / "docs/sdk-changes.md"
        log.write_text("SDK")
        original = b"local rules\r\n<!-- LEWIS-AI-DLC:START -->\r\nold\r\n<!-- LEWIS-AI-DLC:END -->\r\nkeep\r\n"
        agents = self.repo / "AGENTS.md"
        agents.write_bytes(original)
        self.setup_project("--record", "changes=docs/sdk-changes.md")
        result = self.setup_project("--check")
        self.assertEqual(result["records"]["changes"], str(log))
        self.assertEqual(result["records"]["plan"], str(plan))
        self.assertEqual(plan.read_text(), "prior work")
        self.assertTrue(agents.read_bytes().startswith(b"local rules\r\n"))
        self.assertTrue(agents.read_bytes().endswith(b"\r\nkeep\r\n"))
        self.assertNotIn(b"\nold", agents.read_bytes())

    def test_damaged_or_linked_files_stop_before_editing(self):
        target = self.repo / "CLAUDE.md"
        for example in ("Use <!-- LEWIS-AI-DLC:START --> here and <!-- LEWIS-AI-DLC:END --> later",
                        "```md\n<!-- LEWIS-AI-DLC:START -->\nexample\n<!-- LEWIS-AI-DLC:END -->\n```"):
            target.write_text(example)
            self.setup_project(rc=2)
            self.assertEqual(target.read_text(), example)
        target.write_text("<!-- LEWIS-AI-DLC:START -->")
        self.setup_project(rc=2)
        target.unlink()
        target.symlink_to(self.tmp / "other")
        self.setup_project(rc=2)
        self.assertFalse((self.repo / "AGENTS.md").exists())

    def test_controller_reuse_and_reconciliation(self):
        flags = ["--project", PAIR[0]]
        result = self.setup_project(*flags, rc=1)
        self.assertEqual(result["missing"], ["AGENTS.md", "CLAUDE.md"])
        entry = self.tmp / "setup-entry.json"
        entry.write_text(json.dumps(dict(kind="change", paths=result["missing"], symbols=[],
                                         task="setup", change="install", why="tracking", check="pending")))
        self.cli("journal", "append", PAIR[0], "--by", "owner", "--event", "setup", "--file", entry)
        self.assertTrue(self.setup_project("--check", *flags)["ready"])
        (self.repo / "drafts.py").write_text("edit")
        self.assertEqual(self.setup_project("--check", *flags, rc=1)["missing"], ["drafts.py"])
        self.setup_project(*flags, rc=1)
        self.assertEqual(len(self.cli("journal", "show", PAIR[0])["entries"]), 1)

    def test_missing_manifest_cannot_reset_tracking(self):
        result = self.setup_project()
        (Path(result["records"]["changes"]).parent / "setup.json").unlink()
        self.setup_project(rc=2)

    def test_repository_replaced_at_same_path(self):
        self.setup_project()
        self.repo.rename(self.tmp / "old")
        self.repo.mkdir()
        self.setup_project(rc=2)

    def test_wrong_project_or_subdirectory_has_no_side_effects(self):
        self.register()
        other = self.tmp / "other"
        self.git("clone", "--quiet", str(self.repo), str(other))
        self.cli("setup", "--repo", other, "--project", PAIR[0], rc=2)
        self.assertFalse((other / "AGENTS.md").exists())
        nested = self.repo / "sub"
        nested.mkdir()
        self.cli("setup", "--repo", nested, "--project", "new", rc=2)
        self.assertFalse((nested / "CLAUDE.md").exists())

    def test_public_logs_are_not_private_records(self):
        (self.repo / "docs").mkdir()
        path = self.repo / "docs/changes.md"
        path.write_text("published")
        self.git("add", "docs")
        self.assertNotEqual(self.setup_project()["records"]["changes"], str(path))

    def test_existing_plan_reports_verification_separately(self):
        from tests.test_speed import SpeedFixture
        fixture = SpeedFixture()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        fixture.pin()
        view = fixture.cli("progress", PAIR[0])
        self.assertEqual(view["tracking"], "verification")
        self.assertFalse(view["complete"])
