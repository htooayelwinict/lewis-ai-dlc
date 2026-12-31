"""Find tool commands on PATH without running them."""

import os
import re
import stat
import sys

TOOLS = {
    "claude": "Claude Code",
    "codex": "Codex",
    "kiro-cli": "Kiro",
    "grok": "Grok Build",
    "agy": "Antigravity",
    "devin": "Devin CLI",
}


def _first_executable(command: str, directories: list[str]) -> tuple[int, int] | None:
    """Resolve the name before deduplication so a later file cannot replace an alias."""
    for directory in directories:
        path = os.path.join(directory, command)
        try:
            info = os.stat(path)
            if stat.S_ISREG(info.st_mode) and os.access(path, os.X_OK):
                return info.st_dev, info.st_ino
        except OSError:
            continue
    return None


def discover(tools: list[str]) -> list[dict[str, str]]:
    entries = os.environ.get("PATH", "").split(os.pathsep)
    search = [entry for entry in entries if os.path.isabs(entry)]
    if not search:
        return []

    # Reserve both spellings even for explicit requests. On Linux orca may be a screen reader.
    aliases = ("orca-ide", "orca") if sys.platform == "darwin" else ("orca-ide",)
    candidates = [("Orca IDE", aliases)]
    candidates.extend((name, (command,)) for command, name in TOOLS.items())
    for command in dict.fromkeys(tools):
        if command in TOOLS or command in ("orca-ide", "orca"):
            continue
        if re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.+-]*", command):
            candidates.append((command, (command,)))

    rows = []
    seen = set()
    for name, commands in candidates:
        for command in commands:
            identity = _first_executable(command, search)
            if identity is None:
                continue
            if identity not in seen:
                rows.append(dict(name=name, command=command))
                seen.add(identity)
            break
    return rows
