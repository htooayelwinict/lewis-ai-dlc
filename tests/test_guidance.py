"""Guard the public workflow structure without pinning its explanatory prose."""

import re
import unittest
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]


class Guidance(unittest.TestCase):
    def test_workflow_sections_and_skills(self):
        text = (ROOT / "WORKFLOW.md").read_text()
        self.assertEqual(re.findall(r"^## (\d+)\.", text, re.M), list("12345678"))
        sections = {"Brief", "Issue classes", "Loop breaker", "Blockers", "Hard stops", "Diagnosis mode"}
        self.assertFalse(sections - set(re.findall(r"^## (.+?)\s*$", text, re.M)))
        names = {"brainstorming", "systematic-debugging", "writing-plans", "test-driven-development",
                 "requesting-code-review", "receiving-code-review", "verification-before-completion"}
        self.assertFalse(names - set(re.findall(r"superpowers:([\w-]+)", text)))
        self.assertRegex(text, r"(?<![\w-])code-review(?![\w-])")

    def test_research_crosswalk_links(self):
        text = (ROOT / "PRACTICES.md").read_text()
        self.assertIn("## Research crosswalk", text.splitlines())
        links = [urlsplit(url) for url in re.findall(r"https://[^\s)>]+", text)]
        hosts = {link.hostname for link in links}
        for domain in ("github.com", "kiro.dev", "openai.com", "dora.dev"):
            self.assertTrue(any(h == domain or h.endswith("." + domain) for h in hosts), domain)
        self.assertTrue(any(h.endswith(("anthropic.com", "claude.com")) for h in hosts), "Anthropic")
        self.assertTrue(any(link.hostname.endswith(("aws.amazon.com", "aws.github.io"))
                            or (link.hostname == "github.com" and link.path.startswith(("/aws/", "/awslabs/")))
                            for link in links), "AWS")

    def test_portable_skill(self):
        files = {"SKILL.md", "WORKFLOW.md", "PRACTICES.md", "EXAMPLES.md", "CLI.md"}
        for name in sorted(files):
            source = (ROOT / name).read_text()
            for link in re.findall(r"\]\(([^)]+)\)", source):
                target = urlsplit(link)
                if target.scheme:
                    continue
                self.assertIn(target.path or name, files, link)
                if target.fragment:
                    headings = re.findall(r"^#+ (.+)$", (ROOT / (target.path or name)).read_text(), re.M)
                    anchors = {re.sub(r"[^\w -]", "", h.lower()).replace(" ", "-") for h in headings}
                    self.assertIn(target.fragment, anchors, link)
        self.assertIn("[workflow](WORKFLOW.md)", (ROOT / "SKILL.md").read_text())

    def test_distinct_coding_paths_and_portable_status(self):
        workflow = (ROOT / "WORKFLOW.md").read_text()
        type_one = workflow.split("### Type 1 coding")[1].split("### Existing products")[0]
        for phrase in ("all agents", "15 active minutes", "30 cumulative active minutes",
                       "unknown", "parked", "shared candidate", "helper searches", "approval"):
            self.assertIn(phrase, type_one)
        existing = workflow.split("### Existing products")[1].split("### Optional")[0]
        self.assertIn("baseline before editing", existing)
        self.assertIn("reproduce", existing)
        for name in ("SKILL.md", "PRACTICES.md", "EXAMPLES.md", "CLI.md", "README.md"):
            text = (ROOT / name).read_text()
            self.assertIn("Type 1", text)
            self.assertNotIn("as soon as it is usable", text)
        text = (ROOT / "CLI.md").read_text()
        for command in ("source enroll", "source update", "source assemble", "progress PROJECT"):
            self.assertIn(command, text)

    def test_release_tag_links_and_controller_examples(self):
        from dlc.__main__ import parser
        import shlex
        readme = (ROOT / "README.md").read_text()
        self.assertIn("--branch v1.7 ", readme)
        self.assertIn("refs/tags/v1.7^{commit}", readme)
        self.assertNotIn("no published tag", readme)
        cli = (ROOT / "CLI.md").read_text()
        links = re.findall(r"lewis-ai-dlc/blob/([^/]+)/([^)]+)\)", cli)
        self.assertGreaterEqual(len(links), 4)
        for tag, path in links:
            self.assertEqual(tag, "v1.7")
            self.assertTrue((ROOT / path).is_file(), path)
        commands = re.findall(r"^python3 -m dlc (source verify .+)$", cli, re.M)
        self.assertEqual([len(parser().parse_args(shlex.split(cmd)).finding) for cmd in commands], [1, 2])

    def test_tracking_and_recovery_are_portable(self):
        skill = (ROOT / "SKILL.md").read_text()
        for section in ("change-tracking-and-learning", "autonomous-recovery"):
            self.assertIn("WORKFLOW.md#" + section, skill)
        cli = (ROOT / "CLI.md").read_text()
        for command in ("journal start", "journal append", "journal check", "journal show",
                        "--feature-path", "--approval", "--feature "):
            self.assertIn(command, cli)
