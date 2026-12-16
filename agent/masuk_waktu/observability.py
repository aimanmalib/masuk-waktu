"""Sentry: one release per agent version, the same tags on every run, and one issue per kind of failure.

The spans themselves (`invoke_agent`, `chat`, `execute_tool`, token usage) come from Sentry's Pydantic AI integration.
This module adds what the integration cannot know: which version and model ran, which question it was, and whether the
answer was right. What is sent, and what never is, lives in agent/config/sentry.json.
"""

import os
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any

import sentry_sdk
from sentry_sdk.integrations.fastapi import FastApiIntegration
from sentry_sdk.integrations.pydantic_ai import PydanticAIIntegration
from sentry_sdk.traces import Span, new_trace

from .settings import config


def release(version: str) -> str:
    """`release("v1")` is "masuk-waktu@1.0.0"."""
    agent = config("agent")
    return agent["release_prefix"] + agent["versions"][version]["release"]


def one_issue_per_class(event: dict[str, Any], hint: dict[str, Any]) -> dict[str, Any]:
    """Groups our own failures by class, so a hundred loops are one issue and not a hundred."""
    kind = hint["exc_info"][0] if hint.get("exc_info") else None
    if kind is not None and kind.__name__ in config("sentry")["one_issue_per_class"]:
        event["fingerprint"] = [kind.__name__]
    return event


def without_visitor_data(span: dict[str, Any], hint: dict[str, Any]) -> dict[str, Any]:
    """Removes what the SDK's own switches leave in, such as the browser's name."""
    for name in config("sentry")["drop_span_attributes"]:
        span["attributes"].pop(name, None)
    return span


def init(environment: str, version: str, **options: Any) -> None:
    """Start (or restart) the SDK for one version. Without SENTRY_DSN nothing is sent."""
    settings = config("sentry")
    sentry_sdk.init(
        **{
            "dsn": os.environ.get("SENTRY_DSN"),
            "environment": environment,
            "release": release(version),
            "traces_sample_rate": settings["traces_sample_rate"],
            "data_collection": settings["data_collection"],
            "ignore_spans": [{"attributes": {"url.path": path}} for path in settings["ignore_paths"]],
            "before_send": one_issue_per_class,
            "before_send_span": without_visitor_data,
            "integrations": [PydanticAIIntegration(), FastApiIntegration()],
        }
        | options
    )


def annotate(values: dict[str, Any]) -> None:
    """Attributes on the span that is open now; `None` is left out."""
    if span := sentry_sdk.get_current_span():
        span.set_attributes({key: value for key, value in values.items() if value is not None})


@dataclass(frozen=True)
class Trace:
    """The open span around one question."""

    scope: sentry_sdk.Scope
    span: Span

    @property
    def id(self) -> str:
        return self.span.trace_id

    def tag(self, values: dict[str, Any]) -> None:
        """Puts each value on every later span of this run and, as a searchable tag, on every later issue."""
        known = {key: value for key, value in values.items() if value is not None}
        self.scope.set_attributes(known)
        self.scope.set_tags({key: str(value).lower() if isinstance(value, bool) else value for key, value in known.items()})
        self.span.set_attributes(known)

    def score(self, correct: bool, failure: str) -> None:
        """The evaluator's verdict. It arrives after the model spans have closed, so it sits on this span."""
        self.tag({"eval.correct": correct, "eval.failure": failure})


@contextmanager
def traced_run(version: str, alias: str, tags: dict[str, Any] | None = None) -> Iterator[Trace]:
    """One question, isolated from every other: a span of its own, in a trace of its own unless a web request holds one."""
    with sentry_sdk.isolation_scope() as scope:
        if sentry_sdk.get_current_span() is None:
            new_trace()
        with sentry_sdk.start_span(name=f"answer_question {version}", attributes={"sentry.op": "function"}) as span:
            trace = Trace(scope, span)
            trace.tag({"agent.version": version, "model.alias": alias} | (tags or {}))
            try:
                yield trace
            except Exception as error:
                sentry_sdk.capture_exception(error)  # the SDK drops it if the agent integration has already sent it
                raise
