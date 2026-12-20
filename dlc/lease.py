"""The supervisor and its cleanup watcher hold the same per-attempt lock."""

import fcntl
from contextlib import contextmanager

from .ledger import private


@contextmanager
def lease(directory, create=False):
    path = directory / "lease"
    if not create:
        private(path)
    with path.open("xb" if create else "rb") as file:
        fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def held(directory):
    try:
        with lease(directory):
            return False
    except BlockingIOError:
        return True
