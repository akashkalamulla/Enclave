"""Is the worker still alive? Docker asks it every 10 seconds: python -m enclave.worker.alive"""

import sys
import tempfile
import time
from pathlib import Path

FILE = Path(tempfile.gettempdir()) / "enclave-worker-alive"
# The sign of life comes every 5 seconds
FRESH_SECONDS = 60


def note() -> None:
    """Give a sign of life."""
    FILE.touch()


def is_alive() -> bool:
    try:
        last = FILE.stat().st_mtime
    except OSError:
        return False
    # Nor does a time in the future count: then somebody has set the clock back
    return abs(time.time() - last) < FRESH_SECONDS


if __name__ == "__main__":
    sys.exit(not is_alive())
