"""Exercise discovery in an uninitialized project with an isolated search path."""

import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tests.support import CLI, ROOT


class Discovery(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.bin = self.root / "bin"
        self.project = self.root / "project"
        self.home = self.root / "home"
        self.state = self.root / "state"
        for directory in (self.bin, self.project, self.home, self.state):
            directory.mkdir()
        (self.project / "AGENTS.md").write_text("Existing instructions")
        (self.state / "sentinel").write_text("Existing state")
        self.marker = self.home / "ran"
        self.env = dict(HOME=str(self.home), PATH=str(self.bin), PYTHONPATH=str(ROOT))

    def install(self, *names: str) -> None:
        for name in names:
            script = self.bin / name
            script.write_text('#!/bin/sh\n: > "$HOME/ran"\n')
            script.chmod(0o755)

    def snapshot(self) -> dict:
        result = {}
        for path in self.root.rglob("*"):
            mode = path.lstat().st_mode
            content = None
            if stat.S_ISREG(mode):
                content = path.read_bytes()
            elif stat.S_ISLNK(mode):
                content = path.readlink()
            result[path.relative_to(self.root)] = mode, content
        return result

    def rows(self, *args: str) -> list[dict[str, str]]:
        before = self.snapshot()
        proc = subprocess.run([*CLI, "discover", *args], cwd=self.project,
                              env=self.env, capture_output=True, timeout=10)
        self.assertFalse(self.marker.exists())
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(proc.returncode, 0, (proc.stdout, proc.stderr))
        self.assertEqual(proc.stderr, b"")
        result = json.loads(proc.stdout)
        self.assertIsInstance(result, list)
        return result

    def test_inventory_only(self):
        self.install("devin", "grok", "agy", "kiro-cli", "codex", "claude")
        for state in (None, "relative", str(self.state), str(self.home / "absent")):
            if state is None:
                self.env.pop("DLC_STATE", None)
            else:
                self.env["DLC_STATE"] = state
            with self.subTest(state=state):
                self.assertEqual(self.rows(), [
                    {"name": "Claude Code", "command": "claude"},
                    {"name": "Codex", "command": "codex"},
                    {"name": "Kiro", "command": "kiro-cli"},
                    {"name": "Grok Build", "command": "grok"},
                    {"name": "Antigravity", "command": "agy"},
                    {"name": "Devin CLI", "command": "devin"}])

    def test_orca_identity(self):
        self.install("orca", "codex")
        codex = {"name": "Codex", "command": "codex"}
        bare = {"name": "Orca IDE", "command": "orca"}
        self.assertEqual(self.rows(), [bare, codex] if sys.platform == "darwin" else [codex])
        self.install("orca-ide")
        self.assertEqual(self.rows(), [{"name": "Orca IDE", "command": "orca-ide"}, codex])

    def test_literal_names(self):
        self.install("codex", "z-local", "alpha", "off", "orca", "orca-ide", "codex --help")
        (self.bin / "off").chmod(0o644)
        (self.bin / "folder").mkdir()
        os.mkfifo(self.bin / "pipe", 0o700)
        (self.bin / "alias").symlink_to("alpha")
        (self.bin / "broken").symlink_to("missing")
        names = ["z-local", "alpha", "alias", "alpha", "codex", "orca", "orca-ide",
                 "missing", "off", "folder", "pipe", "broken", "/bin/sh", "../bin/alpha",
                 "", "x; : > ran", "$(touch ran)", "codex --help"]
        self.assertEqual(self.rows(*(f"--tool={n}" for n in names)), [
            {"name": "Orca IDE", "command": "orca-ide"},
            {"name": "Codex", "command": "codex"},
            {"name": "z-local", "command": "z-local"},
            {"name": "alpha", "command": "alpha"}])

    def test_fifo_before_executables(self):
        self.install("codex", "local")
        first = self.root / "first"
        first.mkdir()
        for name in ("codex", "local"):
            os.mkfifo(first / name, 0o755)
        self.env["PATH"] = f"{first}:{self.bin}"
        self.assertEqual(self.rows("--tool", "local"), [
            {"name": "Codex", "command": "codex"},
            {"name": "local", "command": "local"}])

    def test_first_executable_already_listed(self):
        self.install("codex", "local")
        first = self.root / "first"
        first.mkdir()
        (first / "local").hardlink_to(self.bin / "codex")
        self.env["PATH"] = f"{first}:{self.bin}"
        self.assertEqual(self.rows("--tool", "local"), [{"name": "Codex", "command": "codex"}])

    def test_path_boundary(self):
        self.install("local", "orca")
        (self.project / "local").symlink_to(self.bin / "local")
        for path in (None, "", ":.:../bin:"):
            if path is None:
                self.env.pop("PATH", None)
            else:
                self.env["PATH"] = path
            with self.subTest(path=path):
                self.assertEqual(self.rows("--tool", "sh", "--tool", "local", "--tool", "orca"), [])
        self.env["PATH"] = f":{self.bin}:{self.bin}"
        if sys.platform.startswith("linux"):
            self.assertEqual(self.rows("--tool", "orca"), [])
        (self.bin / "orca").unlink()
        self.assertEqual(self.rows("--tool", "local"), [{"name": "local", "command": "local"}])
