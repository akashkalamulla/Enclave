"""A phone with an authenticator app, and the clock that it shares with the server."""

import time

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


class Phone:
    def __init__(self, key: str, clock: Clock) -> None:
        self._app = pyotp.TOTP(key)
        self._clock = clock

    def code(self) -> str:
        """What the app shows now. A test that needs the next one moves the clock."""
        return self._app.at(int(self._clock()))

    def next_code(self) -> str:
        """Wait until a new one appears."""
        self._clock.forward(30)
        return self.code()

    def wrong_code(self) -> str:
        """Six digits that are wrong now, and one step before and after."""
        now = int(self._clock())
        good = {self._app.at(now + seconds) for seconds in (-60, -30, 0, 30, 60)}
        return next(
            code for code in ("000000", "111111", "222222", "333333", "444444", "555555") if code not in good
        )
