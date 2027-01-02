"""The rules of D39 about tries, as plain functions. They know no database and no web, so a test can go
through two days in a millisecond."""

from datetime import timedelta

# So many wrong tries, and the address is locked
TRIES = 5
# The first lock, the second one in a row, and every one after that
LOCKS = (timedelta(minutes=15), timedelta(hours=1), timedelta(hours=24))
