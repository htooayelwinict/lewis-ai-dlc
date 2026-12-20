import json
import os
import shlex
import shutil
import subprocess

from tests.support import FIX, PAIR, Sandbox


class Hook(Sandbox):
    def setUp(self):
        super().setUp()
        self.home = self.tmp / "test profile"
        self.home.mkdir()
        config = self.cli("hook-config")
        (self.home / "hooks.json").write_text(json.dumps(config))
        self.handler = shlex.split(config["hooks"]["PreToolUse"][0]["hooks"][0]["command"])
        binary = self.tmp / "codex"
        shutil.copyfile(FIX / "fake_codex.py", binary)
        binary.chmod(0o700)
        self.env["PATH"] = str(self.tmp) + os.pathsep + self.env["PATH"]

    def launch(self, state, prompt="fix", rc=0):
        return self.cli(*self.args("codex", state, "--home", self.home, "--why", "key by version",
                                   "--prompt", prompt), rc=rc)

    def test_real_hook_process_one_claim_only(self):
        result = self.launch(self.register("--tokens", "9"))
        self.assertEqual(result["phase"], "verified")
        self.assertEqual(result["tokens_left"], 1)
        self.assertIn("hook_patch", result["last_result"])
        self.launch(result, rc=2)
        self.assertEqual((self.home / "launches").read_text(), "exec\n")

    def test_missing_hook_claim_denies_even_with_a_good_change(self):
        result = self.launch(self.register(), "skip hook", rc=1)
        self.assertEqual(result["phase"], "terminal")
        self.assertIn("no authorized", result["reason"])
        self.launch(result, rc=2)

    def test_stale_profile_charges_time_but_no_coding_tokens(self):
        initial = self.register("--tokens", "100")
        (self.home / "hooks.json").write_text("{}")
        paused = self.launch(initial, rc=1)
        self.assertFalse((self.home / "launches").exists())
        self.assertLess(paused["wall_ms_left"], initial["wall_ms_left"])
        self.assertEqual((paused["phase"], paused["tokens_left"], paused["incident"]["tokens"]),
                         ("paused", 100, 0))
        self.assertEqual(paused["failures"], 0)
        self.launch(paused, rc=2)
        ready = self.cli(*self.args("reconcile", paused, "--evidence", "confirmed no launch",
                                    actor="owner"))
        self.assertEqual((ready["phase"], ready["tokens_left"]), ("ready", 100))

    def test_stale_config_blocks_launch_and_no_hook_can_reopen_stopped_case(self):
        state = self.register()
        (self.home / "hooks.json").write_text("{}")
        bad = self.launch(state, rc=1)
        self.assertIn("stale", bad["reason"])
        self.assertFalse((self.home / "launches").exists())
        ready = self.cli(*self.args("reconcile", bad, "--evidence", "profile reviewed", actor="owner"))
        one = self.edit(ready, "bad")
        two = self.edit(self.fresh(one), "swap")
        (self.home / "hooks.json").unlink()
        self.launch(two, rc=2)
        self.assertFalse((self.home / "launches").exists())

    def call(self, tool, command, allowed=False):
        event = dict(hook_event_name="PreToolUse", cwd=str(self.repo), tool_name=tool,
                     tool_input={"command": command})
        result = subprocess.run(self.handler, input=json.dumps(event).encode(), cwd=self.repo,
                                env=dict(self.env, DLC_PROJECT=PAIR[0], DLC_BEHAVIOR=PAIR[1]),
                                capture_output=True)
        if allowed:
            self.assertEqual(result.returncode, 0, result.stderr)
        else:
            self.assertEqual(result.returncode, 2, result.stdout)
            self.assertTrue(result.stderr)
            response = json.loads(result.stdout)["hookSpecificOutput"]
            self.assertEqual(response["permissionDecision"], "deny")

    def test_out_of_state_edits_blocked_and_literal_reads_survive(self):
        self.register()
        self.call("Bash", "pwd", allowed=True)
        self.call("exec_command", "cat drafts.py", allowed=True)
        for command in ("ls; touch marker", "echo 1 > file", "cat ../file", "ls\nsh",
                        "cat $(pwd)", "python3 -c pass", "cat .env", "cat .git/config"):
            self.call("Bash", command)
        for tool in ("apply_patch", "Edit", "Write", "mcp__fs__write", "spawn_agent", "unknown"):
            self.call(tool, "change")
        (self.state / "ledger.db").unlink()
        self.call("Bash", "pwd")
        self.call("apply_patch", "patch")
        self.assertFalse((self.state / "ledger.db").exists())
