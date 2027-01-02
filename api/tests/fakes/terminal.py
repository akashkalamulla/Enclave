"""A real terminal window with one program in it. Only there, Ctrl+C is what it is for the owner."""

import os
import pty
import select
import subprocess
import termios
import time
from types import TracebackType


class Terminal:
    def __init__(self, *command: str) -> None:
        self._ours, self._theirs = pty.openpty()
        # setsid --ctty: the program gets this window as its own. Otherwise Ctrl+C would reach nobody
        self._program = subprocess.Popen(  # noqa: S603, only a test says what runs here
            ["/usr/bin/setsid", "--ctty", *command],
            stdin=self._theirs,
            stdout=self._theirs,
            stderr=self._theirs,
        )
        self.said = ""

    def __enter__(self) -> Terminal:
        return self

    def __exit__(
        self, kind: type[BaseException] | None, error: BaseException | None, trace: TracebackType | None
    ) -> None:
        self._program.kill()
        self._program.wait()
        os.close(self._ours)
        os.close(self._theirs)

    def wait_for(self, words: str, seconds: float = 30) -> None:
        """Until the program has said this."""
        end = time.monotonic() + seconds
        while words not in self.said:
            if time.monotonic() > end:
                raise AssertionError(f"It never said {words!r}, only: {self.said[-500:]}")
            self._listen()

    def type(self, line: str) -> None:
        os.write(self._ours, f"{line}\n".encode())

    def press_ctrl_c(self) -> None:
        os.write(self._ours, b"\x03")

    def exit_code(self, seconds: float = 30) -> int | None:
        """None: after this time it still runs."""
        end = time.monotonic() + seconds
        while self._program.poll() is None and time.monotonic() < end:
            self._listen()
        self._listen()
        return self._program.poll()

    def shows_typed_letters(self) -> bool:
        """Not while a password is typed, and always again after that."""
        local_modes = termios.tcgetattr(self._theirs)[3]
        return bool(local_modes & termios.ECHO)

    def _listen(self) -> None:
        while select.select([self._ours], [], [], 0.05)[0]:
            self.said += os.read(self._ours, 65536).decode(errors="replace")
