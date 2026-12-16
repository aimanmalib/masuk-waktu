"""Neuron guard: what each model call cost, and a daily cap per environment that stops the next call.

Cost is the token `usage` in the model's own answer times the rates in agent/config/models.json. The day is the UTC day,
because that is when Cloudflare's free allocation starts again. Caps and the ledger's place are in agent/config/limits.json.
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
    """This environment has used its Neurons for the UTC day. Continue tomorrow."""


class QuotaReached(BudgetExceeded):
    """Cloudflare itself says the account's free allocation is used up. Continue tomorrow."""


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
        self.cap = float(config("limits")["daily_neurons"][environment])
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
        with closing(self._connect()) as db:
            row = db.execute(
                "SELECT COALESCE(SUM(neurons), 0) FROM calls WHERE day = ? AND environment = ?",
                (self._day(), self.environment),
            ).fetchone()
        return float(row[0])

    def check(self, expected: float = 0) -> None:
        """Call before every model request; raises when `expected` more Neurons would not fit under the cap."""
        spent = self.spent()
        if spent >= self.cap or spent + expected > self.cap:
            raise BudgetExceeded(f"{self.environment}: {spent:.0f} of {self.cap:.0f} Neurons used today")

    def record(self, alias: str, input_tokens: int, output_tokens: int) -> float:
        """Call after every model request with the tokens the model reported; returns the Neurons."""
        cost = neurons(alias, input_tokens, output_tokens)
        row = (self.clock(), self._day(), self.environment, alias, input_tokens, output_tokens, cost)
        with closing(self._connect()) as db:
            db.execute("INSERT INTO calls VALUES (?, ?, ?, ?, ?, ?, ?)", row)
        return cost
