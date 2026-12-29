"""Nonblocking OS lock. The OS releases it even after forced termination."""

from contextlib import contextmanager
from pathlib import Path
import os
from backend.db import engine


@contextmanager
def exclusive():
    path = Path(engine.url.database).resolve()
    with open(str(path) + ".instance", "a+b") as f:
        try:
            if os.name == "nt":
                import msvcrt

                f.seek(0)
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as err:
            raise RuntimeError(
                "Database already in use or inaccessible. Close the other local instance first."
            ) from err
        yield
