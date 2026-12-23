"""Tickets that tell the live agent a question is the evaluator's daily canary and not a visitor's.

The evaluator (eval/canary.py) and the agent share one data folder. The evaluator writes a ticket there: a random
conversation id and the Sentry trace it has open. It then asks the public site with that conversation id. The agent
takes the ticket (each works once, for a short time), joins that trace, and counts the question under the canary
environment and its cap. Nothing a visitor can send makes a ticket. Settings are in agent/config/canary.json.
"""

import json
import sqlite3
import time
import uuid
from collections.abc import Callable
from contextlib import closing
from pathlib import Path

from .settings import config

SCHEMA = "CREATE TABLE IF NOT EXISTS tickets (id TEXT PRIMARY KEY, issued REAL NOT NULL, trace TEXT NOT NULL)"


class Tickets:
    """`ledger` is the Neuron ledger's path; the tickets file sits beside it."""

    def __init__(self, ledger: Path, clock: Callable[[], float] = time.time):
        self.path, self.clock = ledger.with_name(config("canary")["tickets_file"]), clock

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self.path, timeout=5, isolation_level=None)

    def issue(self, trace: dict[str, str]) -> str:
        """Writes a ticket for the open trace (its propagation headers) and returns the conversation id to ask with."""
        conversation = uuid.uuid4().hex
        with closing(self._connect()) as db:
            db.execute(SCHEMA)
            db.execute("DELETE FROM tickets WHERE issued < ?", (self.clock() - config("canary")["ticket_seconds"],))
            db.execute("INSERT INTO tickets VALUES (?, ?, ?)", (conversation, self.clock(), json.dumps(trace)))
        return conversation

    def take(self, conversation: str | None) -> dict[str, str] | None:
        """The trace to join, once; None for every other question. A tickets file that is missing or unreadable must
        never cost a visitor an answer, so it also gives None."""
        if conversation is None or not self.path.exists():
            return None
        try:
            with closing(self._connect()) as db:
                row = db.execute("DELETE FROM tickets WHERE id = ? RETURNING issued, trace", (conversation,)).fetchone()
        except sqlite3.Error:
            return None
        if row is None or row[0] < self.clock() - config("canary")["ticket_seconds"]:
            return None
        return json.loads(row[1])
