"""SQLite store for JAKIM answers, and the shared pace keeper that spaces requests out.

One file serves every process on the host (the web agent and the nightly evaluation), so the pace is kept in the
file too: a process reserves the next free slot inside a write transaction, then waits outside it.
"""

import os
import sqlite3
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import date, datetime, time, timedelta
from pathlib import Path

from .settings import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS answers (
    zone TEXT NOT NULL,
    period TEXT NOT NULL,
    day TEXT NOT NULL,
    body TEXT NOT NULL,
    fetched_at REAL NOT NULL,
    expires_at REAL NOT NULL,
    PRIMARY KEY (zone, period, day)
);
CREATE TABLE IF NOT EXISTS pace (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    next_slot REAL NOT NULL
);
"""


def default_path() -> Path:
    """The cache file: the environment variable named in jakim.json, else the default there."""
    jakim = config("jakim")
    return Path(os.environ.get(jakim["cache_path_env"]) or jakim["cache_path_default"]).expanduser()


def key_day(period: str, today: date) -> date:
    """The date an answer is filed under: the month's first day when it is kept to the end of the month."""
    if config("jakim")["cache_valid_until"][period] == "end_of_month":
        return today.replace(day=1)
    return today


def expires(period: str, now: datetime) -> datetime:
    """When an answer fetched at `now` (local time) stops being served from the cache."""
    rule = config("jakim")["cache_valid_until"][period]
    tomorrow = datetime.combine(now.date() + timedelta(days=1), time(), now.tzinfo)
    if rule == "end_of_day":
        return tomorrow
    if rule == "end_of_month":
        first = now.date().replace(day=1)
        following = (first + timedelta(days=32)).replace(day=1)
        return datetime.combine(following, time(), now.tzinfo)
    raise ValueError(f"unknown cache rule {rule!r} for period {period!r}")


class Cache:
    """Answers keyed by zone × period × day, plus the pace slot."""

    def __init__(self, path: Path | str | None = None):
        self.path = Path(path) if path else default_path()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            db.executescript(SCHEMA)

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        db = sqlite3.connect(self.path, timeout=30, isolation_level=None)
        try:
            yield db
        finally:
            db.close()

    def get(self, zone: str, period: str, day: date, now: float) -> str | None:
        """The stored body, if one is still valid at epoch `now`."""
        with self._connect() as db:
            row = db.execute(
                "SELECT body FROM answers WHERE zone = ? AND period = ? AND day = ? AND expires_at > ?",
                (zone, period, day.isoformat(), now),
            ).fetchone()
        return row[0] if row else None

    def put(self, zone: str, period: str, day: date, body: str, fetched_at: float, expires_at: float) -> None:
        with self._connect() as db:
            db.execute(
                "INSERT OR REPLACE INTO answers VALUES (?, ?, ?, ?, ?, ?)",
                (zone, period, day.isoformat(), body, fetched_at, expires_at),
            )

    def reserve_slot(self, now: float, interval: float) -> float:
        """Claims the next request slot and returns how many seconds to wait for it."""
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT next_slot FROM pace WHERE id = 1").fetchone()
            slot = max(now, row[0]) if row else now
            db.execute("INSERT OR REPLACE INTO pace VALUES (1, ?)", (slot + interval,))
            db.execute("COMMIT")
        return slot - now


def wait_for_slot(cache: Cache, clock: Callable[[], float], sleep: Callable[[float], None]) -> None:
    """Blocks until this process may send its next request to JAKIM."""
    delay = cache.reserve_slot(clock(), float(config("jakim")["min_interval_seconds"]))
    if delay > 0:
        sleep(delay)
