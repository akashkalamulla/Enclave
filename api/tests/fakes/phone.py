"""A phone with an authenticator app, and the clock that it shares with the server."""

import time
from collections.abc import Callable

import pyotp


class Clock:
    """Stands still, so a test decides what time it is."""

    def __init__(self) -> None:
        # The middle of a step: a few seconds more or less change nothing
        self.seconds = time.time() // 30 * 30 + 15

    def __call__(self) -> float:
        return self.seconds

    def forward(self, seconds: float) -> None:
        self.seconds += seconds


class App:
    """An authenticator app. It works with every clock, also with a real one."""

    def __init__(self, key: str, clock: Callable[[], float]) -> None:
        self._app = pyotp.TOTP(key)
        self._clock = clock

    def code(self, later: int = 0) -> str:
        """What the app shows now, or that many seconds later."""
        return self._app.at(int(self._clock()) + later)

    def wrong_code(self) -> str:
        """Six digits that are wrong now, and also a minute before and after."""
        good = {self.code(later) for later in (-60, -30, 0, 30, 60)}
        return next(
            code for code in ("000000", "111111", "222222", "333333", "444444", "555555") if code not in good
        )


class Phone(App):
    """It has the clock of the test, so it can wait without waiting."""

    def __init__(self, key: str, clock: Clock) -> None:
        super().__init__(key, clock)
        self._hands = clock

    def next_code(self) -> str:
        """Wait until a new one appears."""
        self._hands.forward(30)
        return self.code()
