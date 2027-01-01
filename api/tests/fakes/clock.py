"""The clock of the worker. So a test can let 15 minutes or two months go by, and nobody has to wait."""

from datetime import UTC, datetime, timedelta


class WorkerClock:
    """The real time, and as much later as a test wants. The entries in the log always have the real one."""

    def __init__(self) -> None:
        self._later = timedelta()

    def __call__(self) -> datetime:
        return datetime.now(UTC) + self._later

    def forward(self, much: timedelta) -> None:
        """Less than nothing is also possible: somebody has corrected the clock of the PC."""
        self._later += much
