"""Neuron guard: what each model call cost, and a cap per environment that stops the next call.

Cost is the token `usage` in the model's own answer times the rates in agent/config/models.json. A cap counts the
UTC day, or the last hours for an environment under `rolling_hours`: the demo, so that a new day does not hide what it used an
hour before. Caps, hours and the ledger's place are in agent/config/limits.json.
"""

import os
import sqlite3
import time
from collections.abc import Callable
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .settings import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS calls (
    at REAL NOT NULL,
    day TEXT NOT NULL,
    environment TEXT NOT NULL,
    model TEXT NOT NULL,
    input_tokens INTEGER NOT NULL,
    output_tokens INTEGER NOT NULL,
    neurons REAL NOT NULL
)
"""


class BudgetExceeded(Exception):
    """This environment has used its Neurons for now. Continue later."""


class QuotaReached(BudgetExceeded):
    """Cloudflare itself says the account's free allocation is used up. Continue later."""


def is_quota_error(body: Any) -> bool:
    """True when an error body says the daily allocation is gone, not that the model is busy for a moment.

    Workers AI answers HTTP 429 for both; only the code or the wording (`quota_error` in limits.json) tells them apart.
    """
    rule = config("limits")["quota_error"]
    if isinstance(body, dict):
        return str(body.get("code")) in rule["codes"] or any(is_quota_error(value) for value in body.values())
    if isinstance(body, list):
        return any(is_quota_error(value) for value in body)
    return isinstance(body, str) and any(phrase in body.lower() for phrase in rule["phrases"])


def neurons(alias: str, input_tokens: int, output_tokens: int) -> float:
    """`neurons("8b", 1_000_000, 0)` is the model's input rate per million tokens."""
    model = config("models")["models"][alias]
    return (input_tokens * model["neurons_per_m_input"] + output_tokens * model["neurons_per_m_output"]) / 1_000_000


def default_path() -> Path:
    limits = config("limits")
    return Path(os.environ.get(limits["ledger_path_env"]) or limits["ledger_path_default"]).expanduser()


class Budget:
    """One environment's Neurons. Every process shares the same ledger file."""

    def __init__(self, environment: str, path: Path | str | None = None, clock: Callable[[], float] = time.time):
        limits = config("limits")
        self.cap = float(limits["daily_neurons"][environment])
        self.rolling_hours = limits["rolling_hours"].get(environment)
        self.environment, self.clock = environment, clock
        self.path = Path(path) if path else default_path()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self._connect()) as db:
            db.execute(SCHEMA)

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self.path, timeout=30, isolation_level=None)

    def _day(self) -> str:
        return datetime.fromtimestamp(self.clock(), UTC).date().isoformat()

    def spent(self) -> float:
        """Neurons used in the last `rolling_hours`, or in this UTC day for an environment without them."""
        if self.rolling_hours:
            where, since = "at > ?", self.clock() - self.rolling_hours * 3600
        else:
            where, since = "day = ?", self._day()
        with closing(self._connect()) as db:
            row = db.execute(
                f"SELECT COALESCE(SUM(neurons), 0) FROM calls WHERE {where} AND environment = ?", (since, self.environment)
            ).fetchone()
        return float(row[0])

    def check(self, expected: float = 0) -> None:
        """Call before every model request; raises when `expected` more Neurons would not fit under the cap."""
        spent = self.spent()
        if spent >= self.cap or spent + expected > self.cap:
            raise BudgetExceeded(f"{self.environment}: {spent:.0f} of {self.cap:.0f} Neurons used")

    def record(self, alias: str, input_tokens: int, output_tokens: int) -> float:
        """Call after every model request with the tokens the model reported; returns the Neurons."""
        cost = neurons(alias, input_tokens, output_tokens)
        row = (self.clock(), self._day(), self.environment, alias, input_tokens, output_tokens, cost)
        with closing(self._connect()) as db:
            db.execute("INSERT INTO calls VALUES (?, ?, ?, ?, ?, ?, ?)", row)
        return cost
