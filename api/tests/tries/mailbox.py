"""The test mailbox, the same one that the owner opens in the browser."""

import secrets
from dataclasses import dataclass
from email import message_from_bytes
from email.policy import default

import httpx2
from helpers import until

API = "http://mailpit:8025/api/v1/"


@dataclass(frozen=True)
class Email:
    subject: str
    text: str


def new_address() -> str:
    return f"test-{secrets.token_hex(4)}@example.com"


class Mailbox:
    """The emails to one address. It deletes none, and for the owner each one stays new.

    Each time it is a new address. So it does not matter what an older run has left here.
    """

    def __init__(self) -> None:
        self.address = new_address()
        self._given_out: set[str] = set()

    async def next_one(self, seconds: float) -> Email | None:
        """The oldest one that it has not given out yet. It waits at most so long for it."""
        waiting: list[str] = []

        async def is_there() -> bool:
            waiting[:] = [one for one in await self._all() if one not in self._given_out]
            return bool(waiting)

        try:
            await until(is_there, seconds)
        except TimeoutError:
            return None
        self._given_out.add(waiting[0])
        async with httpx2.AsyncClient(base_url=API) as mailpit:
            # Not the page of the email: whoever opens that one has read it
            answer = await mailpit.get(f"message/{waiting[0]}/raw")
        email = message_from_bytes(answer.raise_for_status().content, policy=default)
        return Email(email["Subject"], email.get_content())

    async def _all(self) -> list[str]:
        """What Mailpit calls them, the oldest first."""
        async with httpx2.AsyncClient(base_url=API) as mailpit:
            answer = await mailpit.get("search", params={"query": f'to:"{self.address}"'})
        return [one["ID"] for one in answer.raise_for_status().json()["messages"]][::-1]
