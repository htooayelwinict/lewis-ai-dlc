"""Create one throwaway Git fixture with a known duplicate-save failure."""

import os
import shutil
import subprocess
import sys
from pathlib import Path

FIX = Path(__file__).resolve().parent / "fixtures"


def git(repo, *argv, data=None):
    env = dict(PATH=os.environ["PATH"], GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)
    return subprocess.check_output(["git", *argv], cwd=repo, env=env, input=data).decode().strip()


def revision(repo, title="fixture", parent=None):
    # Synthetic test objects only. No user identity, hooks, network or Git configuration.
    git(repo, "add", "-A")
    tree = git(repo, "write-tree")
    who = "Fixture <fixture@example.invalid> 1200000000 +0000"
    previous = f"parent {parent}\n" if parent else ""
    content = f"tree {tree}\n{previous}author {who}\ncommitter {who}\n\n{title}\n"
    return git(repo, "hash-object", "-w", "-t", "commit", "--stdin", data=content.encode())


def create(repo):
    repo.mkdir(mode=0o700)
    git(repo, "init", "--quiet", "--template=")
    shutil.copyfile(FIX / "drafts.py", repo / "drafts.py")
    base = revision(repo)
    git(repo, "update-ref", "HEAD", base)
    return base


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: python3 -m tests.fixture NEW_DIRECTORY")
    print(create(Path(sys.argv[1])))
