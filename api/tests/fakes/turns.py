"""Lets a test see what happens without the order that the server keeps in its memory."""

from contextlib import AbstractAsyncContextManager, nullcontext

from enclave.auth.turns import Turns


class NoTurns(Turns):
    """Everybody decides at once, as if each request had a server of its own. Then only the locks of the
    database keep the order. They must be able to: other routes change the same rows, and wait for no turn."""

    def to_decide(self) -> AbstractAsyncContextManager[None, None]:
        return nullcontext()
