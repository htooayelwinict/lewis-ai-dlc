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
