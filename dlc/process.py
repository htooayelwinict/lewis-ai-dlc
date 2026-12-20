"""Bounded POSIX process groups, separate evidence streams and Codex JSONL metering."""

import contextlib
import json
import os
import selectors
import signal
import socket
import subprocess
import sys
import time

from .ledger import digest, require


def check_platform():
    require(sys.version_info >= (3, 11) and
            all(hasattr(os, name) for name in ("fork", "setpgid", "waitid", "P_PID", "WNOWAIT", "WEXITED", "WNOHANG")),
            "supervision needs POSIX waitid with WNOWAIT (Linux Python 3.11+, macOS 3.13+)")


def left(deadline):
    seconds = deadline - time.monotonic()
    require(seconds > 0, "wall time exceeded")
    return seconds


def clean_env(home):
    # No inherited Git index, Python paths, agent settings or credentials.
    return dict(PATH=os.pathsep.join(p for p in os.get_exec_path() if os.path.isabs(p)),
                HOME=str(home), TMPDIR=str(home), LANG="C", PYTHONUTF8="1",
                GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull,
                GIT_NO_REPLACE_OBJECTS="1", GIT_TERMINAL_PROMPT="0",
                GIT_ALLOW_PROTOCOL="", GIT_NO_LAZY_FETCH="1", GIT_OPTIONAL_LOCKS="0")


class Meter:
    """A single exec turn. Usage includes cached input, counted once."""
    def __init__(self, limit):
        self.limit = limit
        self.buffer = b""
        self.tokens = None

    def feed(self, chunk):
        self.buffer += chunk
        while b"\n" in self.buffer:
            line, self.buffer = self.buffer.split(b"\n", 1)
            require(self.tokens is None, "unexpected event after turn completion")
            event = json.loads(line)
            require(isinstance(event, dict) and isinstance(event.get("type"), str),
                    "invalid JSONL event")
            kind = event["type"]
            require(kind not in {"error", "turn.failed"}, "coding turn failed")
            if kind == "turn.completed":
                usage = event.get("usage")
                require(isinstance(usage, dict), "missing usage")
                counts = [usage.get(k) for k in ("input_tokens", "output_tokens")]
                require(all(type(n) is int and n >= 0 for n in counts) and sum(counts) > 0,
                        "invalid token counts")
                self.tokens = sum(counts)
                require(self.limit is None or self.tokens <= self.limit, "token budget exceeded")

    def finish(self):
        require(not self.buffer and self.tokens is not None, "missing or incomplete JSONL usage")
        return self.tokens


def kill_group(pid):
    with contextlib.suppress(ProcessLookupError):
        os.killpg(pid, signal.SIGKILL)


@contextlib.contextmanager
def watched_group(deadline):
    """Create the group before exec. The watcher inherits the lease and owns the group."""
    owner, guard = socket.socketpair()
    with owner, guard:
        watcher = os.fork()
        if watcher == 0:
            try:
                owner.close()
                os.setpgid(0, 0)
                try:
                    guard.settimeout(left(deadline))
                    guard.sendall(b"R")
                    guard.recv(1)  # EOF if the supervisor dies, even inside Popen.
                finally:
                    kill_group(os.getpid())
            finally:
                os._exit(0)
        armed = False
        try:
            guard.close()
            owner.settimeout(min(1, left(deadline)))
            require(owner.recv(1) == b"R", "cleanup watcher failed to start")
            armed = True
            left(deadline)
            yield watcher
        finally:
            if armed:
                kill_group(watcher)
            else:
                with contextlib.suppress(ProcessLookupError):
                    os.kill(watcher, signal.SIGKILL)
            end = time.monotonic() + 1
            while not os.waitpid(watcher, os.WNOHANG)[0]:
                require(time.monotonic() < end, "cleanup watcher did not exit")
                time.sleep(0.001)


@contextlib.contextmanager
def group(argv, cwd, env, deadline, *, on_launch=None):
    check_platform()
    left(deadline)
    with watched_group(deadline) as pgid:
        # The watcher is ready. Popen may start a child even if it never returns.
        if on_launch is not None:
            on_launch(possible=True)
        try:
            child = subprocess.Popen(argv, cwd=cwd, env=env, stdin=subprocess.DEVNULL,
                                     stdout=subprocess.PIPE, stderr=subprocess.PIPE, process_group=pgid)
        except OSError as exc:
            # Only a path-specific exec/chdir failure proves the editor never ran.
            if on_launch is not None and exc.filename is not None and not isinstance(exc, InterruptedError):
                on_launch(possible=False)
            raise
        try:
            yield child, pgid
        finally:
            kill_group(pgid)
            child.stdout.close()
            child.stderr.close()
            child.wait(timeout=1)


def execute(argv, cwd, env, deadline, evidence, name, logs, meter=None, *, on_launch=None):
    """Keep the leader unreaped through cleanup, even if a descendant holds a pipe."""
    data = {"out": bytearray(), "err": bytearray()}
    try:
        with (group(argv, cwd, env, deadline, on_launch=on_launch) as (proc, pgid),
              selectors.DefaultSelector() as selector):
            selector.register(proc.stdout, selectors.EVENT_READ, "out")
            selector.register(proc.stderr, selectors.EVENT_READ, "err")
            ended = False
            while selector.get_map() or not ended:
                wait = min(left(deadline), 0.05 if selector.get_map() else 0.002)
                for key, _ in selector.select(wait):
                    chunk = os.read(key.fd, 65536)
                    if not chunk:
                        selector.unregister(key.fd)
                        continue
                    stream = data[key.data]
                    stream.extend(chunk)
                    require(len(stream) <= 4 * 1024 * 1024, "output limit exceeded")
                    if meter and key.data == "out":
                        meter.feed(chunk)
                if not ended:
                    ended = os.waitid(os.P_PID, proc.pid, os.WEXITED | os.WNOHANG | os.WNOWAIT)
                    if ended:
                        kill_group(pgid)
        left(deadline)
        return proc.returncode
    finally:
        for suffix, content in data.items():
            path = evidence / f"{name}.{suffix}"
            with path.open("xb") as f:
                f.write(content)
            logs[path.name] = digest(content)
