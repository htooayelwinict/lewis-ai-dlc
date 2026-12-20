"""Bounded POSIX process groups, separate evidence streams and Codex JSONL metering."""

import contextlib
import errno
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


def _stop_helper(pid):
    with contextlib.suppress(ProcessLookupError):
        os.kill(pid, signal.SIGKILL)


@contextlib.contextmanager
def _helper(ready_by, run, *args):
    """Keep a direct child and its private socket until the owner finishes."""
    owner, peer = socket.socketpair()
    with owner, peer:
        pid = os.fork()
        if pid == 0:
            try:
                owner.close()
                os.setpgid(0, 0)
                peer.sendall(b"R")
                run(peer, *args)
            finally:
                os._exit(0)
        armed = False
        try:
            peer.close()
            owner.settimeout(left(ready_by))
            require(owner.recv(1) == b"R", "cleanup watcher failed to start")
            armed = True
            yield pid, owner
        finally:
            if not armed:
                _stop_helper(pid)
            owner.close()
            end = time.monotonic() + 1
            while not os.waitpid(pid, os.WNOHANG)[0]:
                require(time.monotonic() < end, "cleanup helper did not exit")
                time.sleep(0.001)


def _lead(peer):
    # Both the supervisor and the watchdog hold the other end. EOF protects
    # the group even if both die during a handoff, including inside Popen.
    try:
        peer.recv(1)
    finally:
        kill_group(os.getpid())


def _watch(peer, pgid, deadline):
    # This process lives outside the target group so it can report success.
    remaining = deadline - time.monotonic()
    if remaining > 0:
        peer.settimeout(remaining)
        try:
            if peer.recv(1) == b"S":  # The supervisor will stop the group.
                return
        except (TimeoutError, ConnectionResetError):
            pass
    try:
        os.killpg(pgid, signal.SIGKILL)
    except PermissionError:
        peer.sendall(b"P")
    except ProcessLookupError:
        return
    else:
        peer.sendall(b"K")


@contextlib.contextmanager
def watched_group(deadline):
    """Reserve the group leader until the watchdog and all signalling finish."""
    ready_by = min(deadline, time.monotonic() + 1)
    with (_helper(ready_by, _lead) as (pgid, _),
          _helper(ready_by, _watch, pgid, deadline) as (watcher, control)):
        try:
            left(deadline)
            yield pgid
        finally:
            # Only a receipt sent after killpg succeeded transfers cleanup.
            # EOF, including a lost watchdog, leaves it with the supervisor.
            control.settimeout(0.05)
            receipt = b""
            try:
                if time.monotonic() < deadline:
                    with contextlib.suppress(BrokenPipeError, ConnectionResetError):
                        control.sendall(b"S")
                receipt = control.recv(1)
            except ConnectionResetError:
                pass
            except TimeoutError:
                _stop_helper(watcher)
            if receipt != b"K":
                kill_group(pgid)
            if receipt == b"P":
                raise PermissionError(errno.EPERM, "watcher denied permission to stop group")


def group(argv, cwd, env, deadline, *, on_launch=None):
    return _group(argv, cwd, env, deadline, on_launch, contextlib.ExitStack())


@contextlib.contextmanager
def _group(argv, cwd, env, deadline, on_launch, watch):
    check_platform()
    left(deadline)
    child = None
    try:
        with watch:
            pgid = watch.enter_context(watched_group(deadline))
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
            yield child, pgid
    finally:
        if child is not None:
            child.stdout.close()
            child.stderr.close()
            child.wait(timeout=1)


def execute(argv, cwd, env, deadline, evidence, name, logs, meter=None, *, on_launch=None):
    """Keep the leader unreaped through cleanup, even if a descendant holds a pipe."""
    data = {"out": bytearray(), "err": bytearray()}
    watch = contextlib.ExitStack()
    try:
        with (_group(argv, cwd, env, deadline, on_launch, watch) as (proc, _),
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
                        # Stop descendants now, then drain both pipes. Closing
                        # the stack consumes the same cleanup used on errors.
                        watch.close()
        left(deadline)
        return proc.returncode
    finally:
        for suffix, content in data.items():
            path = evidence / f"{name}.{suffix}"
            with path.open("xb") as f:
                f.write(content)
            logs[path.name] = digest(content)
