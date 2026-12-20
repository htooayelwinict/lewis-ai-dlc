import json
import subprocess

from tests.support import FIX, PAIR, PY, ROOT, Sandbox


class Example(Sandbox):
    def test_one_reviewed_patch_file_is_verified_before_export(self):
        self.register()
        ready = self.cli("status", *PAIR)
        proposal = self.tmp / "reviewed.patch"
        proposal.write_text(
            "--- a/drafts.py\n+++ b/drafts.py\n@@ -1,2 +1,3 @@\n"
            " def save(rows, draft, version):\n-    rows.append((draft, version))\n"
            "+    if (draft, version) not in rows:\n+        rows.append((draft, version))\n")
        verified = self.edit(ready, actor="patch-worker", why="match draft and version", rc=0,
                             command=["git", "apply", "--whitespace=error", proposal])
        self.assertEqual(verified["phase"], "verified")
        self.assertEqual(self.git("status", "--porcelain"), "")
        patch = self.invoke("export", *PAIR, "--expect", verified["version"])
        self.assertEqual(patch.returncode, 0, patch.stderr)
        self.git("apply", "--check", "-", data=patch.stdout)

    def test_new_fixture_is_reproducible_and_never_replaces_an_existing_directory(self):
        work = self.tmp / "example"
        cmd = [PY, "-B", "-m", "tests.fixture", work]
        proc = subprocess.run(cmd, cwd=ROOT, env=self.env, capture_output=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual((work / "drafts.py").read_bytes(), (FIX / "drafts.py").read_bytes())
        reg = self.register("--repo", work)
        self.edit(reg, "good", rc=0)
        (work / "drafts.py").write_text("preserve me")
        proc = subprocess.run(cmd, cwd=ROOT, env=self.env, capture_output=True)
        self.assertNotEqual(proc.returncode, 0)
        self.assertEqual((work / "drafts.py").read_text(), "preserve me")

    def test_benchmark_runs_direct_and_supervised_checks(self):
        proc = subprocess.run([PY, "-B", "-m", "tests.benchmark", "--samples", "2"],
                              env=self.env, cwd=ROOT, capture_output=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        result = json.loads(proc.stdout)
        for key in ("original", "direct", "supervised", "overhead", "hook_allow",
                    "hook_deny", "status"):
            self.assertGreaterEqual(result["ms"][key]["p95"], result["ms"][key]["p50"])
