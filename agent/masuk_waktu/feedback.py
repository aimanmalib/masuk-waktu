"""User Feedback on one answer: the visitor says the time is right or wrong, and Sentry files it on that answer's trace.

The installed SDK (sentry-sdk 3.1.0) has no feedback function, so this module builds the envelope item Sentry's
feedback spec describes (https://develop.sentry.dev/sdk/telemetry/feedbacks/): item type `feedback`, an event payload
with `contexts.feedback.message`, and the answer's trace in `contexts.trace`. It goes out through the SDK's own
transport, so the DSN stays in the agent and never reaches the browser.

Only a trace this agent answered with a card, recently, takes feedback, and only once. Settings: agent/config/feedback.json.
"""

import re
import time
import uuid
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Literal

import sentry_sdk
from sentry_sdk.envelope import Envelope, Item, PayloadRef

from .settings import config

Verdict = Literal["right", "wrong"]


@dataclass(frozen=True)
class Answered:
    """What the feedback is about: the answer's trace and span, its zone and day, and where it ran."""

    trace_id: str
    span_id: str
    zone: str
    date: str
    version: str
    release: str
    environment: str | None
    at: float


class Answers:
    """The answers that may still get feedback, newest last. Kept in memory: one agent process, like the conversations."""

    def __init__(self, clock: Callable[[], float] = time.monotonic):
        self.clock = clock
        self.open: OrderedDict[str, Answered] = OrderedDict()

    def remember(self, answered: Answered) -> None:
        self.open[answered.trace_id] = answered
        self.open.move_to_end(answered.trace_id)
        while len(self.open) > config("feedback")["remember_answers"]:
            self.open.popitem(last=False)

    def take(self, trace_id: str) -> Answered | None:
        """The answer behind `trace_id`, once; None when this agent gave no such answer or it is too old."""
        answered = self.open.pop(trace_id, None)
        if answered is None or answered.at < self.clock() - config("feedback")["remember_seconds"]:
            return None
        return answered


def message(verdict: Verdict, note: str | None) -> str:
    """The feedback text: the verdict as a sentence, then the visitor's note with anything like an e-mail removed."""
    settings = config("feedback")
    text = settings["verdicts"][verdict]
    note = re.sub(settings["redact"]["pattern"], settings["redact"]["with"], (note or "").strip())
    return f"{text} {note}" if note else text


def payload(answered: Answered, verdict: Verdict, note: str | None, event_id: str, now: float) -> dict[str, Any]:
    """The feedback event: no user, no contact, no request; the trace and the answer's zone and day as tags."""
    event: dict[str, Any] = {
        "event_id": event_id,
        "timestamp": now,
        "platform": "python",
        "type": "feedback",
        "level": "info",
        "release": answered.release,
        "tags": {"feedback.verdict": verdict, "agent.version": answered.version, "zone": answered.zone, "date": answered.date},
        "contexts": {
            "feedback": {"message": message(verdict, note)},
            "trace": {"trace_id": answered.trace_id, "span_id": answered.span_id},
        },
    }
    if answered.environment:
        event["environment"] = answered.environment
    return event


def send(answered: Answered, verdict: Verdict, note: str | None) -> str | None:
    """Sends the feedback; its id, or None when the SDK has nowhere to send it (no DSN)."""
    client = sentry_sdk.get_client()
    transport = getattr(client, "transport", None)
    if not client.is_active() or transport is None:
        return None
    event_id = uuid.uuid4().hex
    event = payload(answered, verdict, note, event_id, time.time())
    event.setdefault("environment", client.options.get("environment"))
    envelope = Envelope(headers={"event_id": event_id})
    envelope.add_item(Item(payload=PayloadRef(json=event), type="feedback"))
    transport.capture_envelope(envelope)
    return event_id
