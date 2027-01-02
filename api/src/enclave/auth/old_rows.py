"""What a stranger can fill has an end (D39): every night, the worker deletes what is old enough."""

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker


async def delete_old_rows(sessions: async_sessionmaker[AsyncSession]) -> None:
    """Until nothing old is left. What is old enough, only the function in the database decides.

    One call takes at most 10,000 rows of each kind, because a command has 30 seconds. Each call is saved by
    itself. So what is gone stays gone, also when the worker stops in the middle.
    """
    gone = None
    while gone != 0:
        async with sessions.begin() as session:
            gone = await session.scalar(select(func.delete_old_rows()))
