"""Read immutable local objects. Only temporary Git metadata is ever writable."""

import os
import re
import subprocess
from pathlib import Path

from .ledger import Refused, require
from .process import clean_env, left


def git(cwd, env, deadline, *args, data=None):
    result = subprocess.run(["git", "-c", "core.hooksPath=" + os.devnull, *args],
                            cwd=cwd, env=env, capture_output=True, input=data,
                            timeout=left(deadline))
    require(result.returncode == 0, f"git {args[0]} failed: " +
            result.stderr[:512].decode(errors="replace").strip())
    return result.stdout


def repository(path, deadline):
    path = Path(path).resolve(strict=True)
    env = clean_env(path)
    base = git(path, env, deadline, "rev-parse", "--verify", "HEAD^{commit}").decode().strip()
    objects = git(path, env, deadline, "rev-parse", "--path-format=absolute",
                  "--git-path", "objects").decode().strip()
    require(os.pathsep not in objects, "unsupported object store path")
    return dict(repo=str(path), base=base, objects=objects)


def check_commit(policy, head, deadline):
    require(isinstance(head, str) and len(head) == len(policy["base"])
            and re.fullmatch("[0-9a-f]+", head), "full lowercase commit ID required")
    repo = Path(policy["repo"])
    # "cat-file commit" alone dereferences an annotated tag.
    require(git(repo, clean_env(repo), deadline, "cat-file", "-t", head) == b"commit\n",
            "head must name the commit itself")


def descendant(policy, new, deadline):
    check_commit(policy, new, deadline)
    repo = Path(policy["repo"])
    try:
        git(repo, clean_env(repo), deadline, "merge-base", "--is-ancestor", policy["base"], new)
    except Refused as exc:
        raise Refused("could not prove a descendant base; inspect local history") from exc


def inspect_commit(policy, head, expected_tree, deadline):
    check_commit(policy, head, deadline)
    repo = Path(policy["repo"])
    data = git(repo, clean_env(repo), deadline, "cat-file", "commit", head)
    lines = data.split(b"\n", 3)
    require(lines[0] == b"tree " + expected_tree.encode()
            and lines[1] == b"parent " + policy["base"].encode()
            and not lines[2].startswith(b"parent "), "tree or single parent differs from verification")


class Snapshot:
    """One working tree, no .git pointer. Read base objects through a private index."""

    def __init__(self, policy, directory, storage, deadline):
        self.deadline = deadline
        self.base = policy["base"]
        self.cwd = directory / "work"
        self.cwd.mkdir()
        self.env = clean_env(storage)
        meta = storage / "metadata"
        fmt = "sha1" if len(self.base) == 40 else "sha256"
        self.git("init", "--bare", "--quiet", "--template=", "--object-format=" + fmt, str(meta))
        self.env.update(GIT_DIR=str(meta), GIT_WORK_TREE=str(self.cwd),
                        GIT_ALTERNATE_OBJECT_DIRECTORIES=policy["objects"])
        self.git("read-tree", "--reset", "-u", self.base)
        self.validate()

    def git(self, *args, data=None):
        return git(self.cwd, self.env, self.deadline, *args, data=data)

    def validate(self):
        require(not os.path.lexists(self.cwd / ".git"), "unexpected Git metadata in scratch")
        require(not os.path.lexists(self.cwd / ".codex"), "project Codex configuration unsupported")
        for entry in self.git("ls-files", "--stage", "-z").split(b"\0"):
            if entry:
                require(entry.startswith((b"100644 ", b"100755 ")),
                        "only regular files supported (no symlinks or submodules)")

    def snapshot(self):
        # Include untracked and ignored files so they cannot silently help verification.
        self.git("add", "-f", "-A", "--", ".")
        self.validate()
        return self.git("write-tree").decode().strip()

    def candidate(self):
        tree = self.snapshot()
        patch = self.git("diff", "--cached", "--binary", "--full-index", "--no-renames",
                         "--no-ext-diff", "--no-textconv", self.base, "--")
        return tree, patch

    def require_scope(self, paths):
        changed = self.git("diff", "--cached", "--no-renames", "--name-only", "-z",
                           self.base, "--").split(b"\0")[:-1]
        require(changed and set(changed) <= {p.encode() for p in paths},
                "replacement changed a file outside the approved feature")

    def replay(self, tree, patch):
        # Reconstruct from the patch in a clean directory. Never verify the editor's cwd.
        self.cwd = self.cwd.parent / "verify"
        self.cwd.mkdir()
        self.env["GIT_WORK_TREE"] = str(self.cwd)
        self.git("read-tree", self.base)
        self.git("apply", "--cached", "--binary", "--whitespace=nowarn", "-", data=patch)
        actual = self.git("write-tree").decode().strip()
        require(tree is None or actual == tree, "patch did not reproduce candidate")
        self.git("checkout-index", "--all", "--index")
        return actual
