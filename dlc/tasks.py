"""Trusted offline task plans and the files visible to each invocation."""

import hashlib
import json
import math
import os
import platform
import shutil
import stat
import sys
from pathlib import Path

from .ledger import digest, encode, identifier, require
from .process import clean_env, left


def relative(name):
    require(isinstance(name, str) and name and "\0" not in name, "expected a relative path")
    path = Path(name)
    require(not path.is_absolute() and str(path) == name and ".." not in path.parts
            and ".git" not in path.parts, f"unsafe task path: {name}")
    return path


def load_plan(path, repo, root):
    """Compile prerequisites once. Forward references and cycles are invalid."""
    repo = repo.resolve(strict=True)
    path = path.resolve(strict=True)
    require(repo.is_dir() and not repo.is_relative_to(root) and not root.is_relative_to(repo),
            "keep the source directory and store separate")
    require(not path.is_relative_to(repo) and not path.is_relative_to(root) and path.is_file()
            and path.stat().st_size <= 65536, "supply a trusted plan outside the store and source tree")
    spec = json.loads(path.read_bytes())
    require(set(spec) == {"mode", "runtime", "tasks"} and spec["mode"] in ("new", "existing")
            and isinstance(spec["runtime"], str) and spec["runtime"].strip(), "invalid mode or runtime")
    tasks = spec["tasks"]
    require(isinstance(tasks, list) and 3 <= len(tasks) <= 100, "expected 3 to 100 tasks")
    entry = "flow" if spec["mode"] == "new" else "baseline"
    seen, outputs = {}, set()
    for i, task in enumerate(tasks):
        require(isinstance(task, dict) and set(task) <= {
            "id", "kind", "argv", "inputs", "outputs", "needs", "seconds", "expect"
        }, "unknown task fields")
        name = identifier(task["id"])
        kind = task["kind"]
        require(name not in seen, "duplicate task ID")
        allowed = (entry,) if not i else ("full",) if i == len(tasks) - 1 else ("build", "focus")
        require(kind in allowed, f"expected {allowed} at {name}")
        seconds = task["seconds"]
        require(type(seconds) in (float, int) and math.isfinite(seconds) and 0 < seconds <= 86400,
                "set a positive task limit of at most one day")
        expect = task.setdefault("expect", 0)
        require(type(expect) is int and (expect == 0 or (kind == "baseline" and expect == 10)),
                "only a baseline can expect a product mismatch (10)")
        argv = task["argv"]
        require(isinstance(argv, list) and argv and all(isinstance(a, str) and "\0" not in a for a in argv)
                and argv[0] and ("/" not in argv[0] or Path(argv[0]).is_absolute()),
                "use direct argv with an installed program")
        # A historical baseline may refer to a tool that has since been removed.
        program = argv[0] if kind == "baseline" else executable(argv[0], repo)[0]
        needs = task.setdefault("needs", [])
        for key in ("inputs", "outputs", "needs"):
            values = task.setdefault(key, [])
            require(isinstance(values, list) and all(isinstance(v, str) for v in values)
                    and len(values) == len(set(values)), f"invalid {key} for {name}")
            values.sort()
        require(task["inputs"], f"declare inputs for {name}")
        for value in task["inputs"]:
            relative(value)
        require(bool(task["outputs"]) == (kind == "build"), "only builds declare required outputs")
        for value in task["outputs"]:
            p = relative(value)
            require(p.parts and not any(p.is_relative_to(q) or q.is_relative_to(p) for q in outputs),
                    "overlapping output paths")
            outputs.add(p)
        require(set(needs) <= seen.keys(), "dependencies must name earlier tasks")
        parents = set(seen) if kind == "full" else set(needs)
        if i:
            parents.add(tasks[0]["id"])
        for parent in list(parents):
            parents.update(seen[parent])
        task["needs"] = seen[name] = sorted(parents)
        task["artifacts"] = sorted(t["id"] for t in tasks[:i]
                                   if t["id"] in parents and t["kind"] == "build")
        task["contract"] = digest(encode([program, argv[1:], task["inputs"],
                                          task["outputs"], task["artifacts"]]))
    require(any(t["kind"] == "focus" for t in tasks), "declare at least one focused check")
    return dict(spec, repo=str(repo))


def describe(path, deadline, destination=None):
    left(deadline)
    info = path.lstat()
    require(stat.S_ISREG(info.st_mode), f"expected a regular file: {path}")
    checksum = hashlib.sha256()
    with path.open("rb") as stream:
        while chunk := stream.read(1024 * 1024):
            checksum.update(chunk)
            if destination is not None:
                destination.write(chunk)
            left(deadline)
    return [stat.S_IMODE(info.st_mode) & 0o777, checksum.hexdigest()]


def artifact(directory, name, deadline):
    left(deadline)
    path = directory / relative(name)
    require(path.resolve(strict=True) == path and path.stat().st_size > 0,
            f"missing, empty or linked output: {name}")
    return describe(path, deadline)


def sources(repo, inputs, memo, deadline):
    files = {}

    def visit(path):
        left(deadline)
        name = str(path.relative_to(repo))
        if name in files:
            return
        info = path.lstat()
        if stat.S_ISDIR(info.st_mode):
            # Scratch already has a root. Only its children are staged inputs.
            if path != repo:
                files[name] = None
            for child in path.iterdir():
                if child != repo / ".git":
                    require(child.name != ".git", "nested repositories are unsupported")
                    visit(child)
        else:
            identity = (path, info.st_dev, info.st_ino, info.st_mode, info.st_size,
                        info.st_mtime_ns, info.st_ctime_ns)
            if identity not in memo:
                memo[identity] = describe(path, deadline)
            files[name] = memo[identity]

    for name in inputs:
        left(deadline)
        path = repo / relative(name)
        require(path.resolve(strict=True) == path, f"linked input: {name}")
        visit(path)
    for name in inputs:
        for parent in Path(name).parents:
            if parent.parts:
                files.setdefault(str(parent), None)
    return files


def executable(program, repo):
    search = clean_env(Path.cwd())["PATH"]
    command = shutil.which(program, path=search)
    require(command and Path(command).is_absolute(), f"cannot find program: {program}")
    binary = Path(command).resolve(strict=True)
    require(binary.name not in {"sh", "bash", "dash", "zsh", "ksh", "fish", "env"}
            and not binary.is_relative_to(repo), "use an installed tool directly, without a shell")
    return command, binary, search


def image(spec, task, parents, memo, deadline):
    """Hash actual worktree bytes, including untracked and ignored files in declared trees."""
    program = task["argv"][0]
    if program not in memo:
        command, binary, search = executable(program, spec["repo"])
        memo[program] = [command, str(binary), describe(binary, deadline), search]
    tool = memo[program]
    files = sources(Path(spec["repo"]), task["inputs"], memo, deadline)
    outputs = task["outputs"] + [p for n in task["artifacts"] for p in parents[n]["outputs"]]
    for path in outputs:
        require(path not in files and all(files.get(str(p)) is None for p in Path(path).parents),
                f"output conflicts with an input: {path}")
    # Ordering gates control admission. Only artifacts enter ordinary task
    # scratch. The full task additionally certifies the whole plan candidate.
    dependencies = task["needs"] if task["kind"] == "full" else task["artifacts"]
    upstream = [(n, parents[n]["key"], parents[n]["outputs"]) for n in dependencies]
    runtime = [spec["runtime"], sys.version, platform.system(), platform.release(), platform.machine()]
    key = digest(encode([2, runtime, tool, task["argv"][1:], files, task["outputs"], task["expect"], upstream]))
    left(deadline)
    return key, [tool[0], *task["argv"][1:]], files


def copy_files(source, target, files, deadline):
    for name, expected in files.items():
        left(deadline)
        path = target / name
        if expected is None:
            path.mkdir(parents=True, exist_ok=True)
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        require(not path.exists(), f"overlapping task input or output: {name}")
        with path.open("xb") as destination:
            actual = describe(source / name, deadline, destination)
        require(actual == expected, f"changed while copying: {name}")
        path.chmod(expected[0])
