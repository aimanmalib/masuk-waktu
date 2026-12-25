"""What one question did: the record the web page, the evaluator and Sentry all read the same numbers from."""

import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any

from .jakim import JakimAnswer, PrayerDay
from .settings import config


class ToolBudgetExceeded(Exception):
    """The model asked for more tool calls than one question may use: a loop."""


@dataclass
class ToolCall:
    name: str
    arguments: dict[str, Any]
    status: str | None = None  # JAKIM's own status; None when JAKIM was not reached
    payload_bytes: int | None = None  # what the model has to read back
    ms: int | None = None
    error: str | None = None  # the exception the tool raised, by class name


@dataclass
class ModelCall:
    input_tokens: int
    output_tokens: int
    ms: int


@dataclass
class Run:
    """Filled in while the agent works, so a run that fails still shows how far it got."""

    tool_calls: list[ToolCall] = field(default_factory=list)
    steps: list[ToolCall | ModelCall] = field(default_factory=list)  # model and tool calls in the order they happened
    model_calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    neurons: float = 0
    latency_ms: int = 0
    answer: str | None = None
    language: str | None = None  # of the question, for the versions that answer in it (language.py)
    zone: str | None = None
    day: PrayerDay | None = None
    ask_back: str | None = None  # version 3.2: the fixed question back that ends this run (asking.py)

    def start_tool(self, name: str, arguments: dict[str, Any]) -> ToolCall:
        call = ToolCall(name, arguments)
        self.tool_calls.append(call)
        self.steps.append(call)
        limit = config("agent")["max_tool_calls"]
        if len(self.tool_calls) > limit:
            call.error = ToolBudgetExceeded.__name__
            raise ToolBudgetExceeded(f"more than {limit} tool calls for one question")
        return call

    @contextmanager
    def tool(self, name: str, arguments: dict[str, Any]) -> Iterator[ToolCall]:
        """One tool call, timed; an exception it raises is kept by class name and raised on."""
        call = self.start_tool(name, arguments)
        started = time.monotonic()
        try:
            yield call
        except Exception as error:
            call.error = type(error).__name__
            raise
        finally:
            call.ms = round((time.monotonic() - started) * 1000)

    def keep(self, answer: JakimAnswer, day: PrayerDay | None = None) -> None:
        """Remembers the last good JAKIM row for the answer card: `day` when the tool picked one, else the only day in
        the answer. Several days and no pick leave no single row to show."""
        if not answer.no_record:
            self.zone, self.day = answer.zone, day or (answer.days[0] if len(answer.days) == 1 else None)

    def add_usage(self, input_tokens: int, output_tokens: int, neurons: float, ms: int = 0) -> None:
        self.steps.append(ModelCall(input_tokens, output_tokens, ms))
        self.model_calls += 1
        self.input_tokens += input_tokens
        self.output_tokens += output_tokens
        self.neurons += neurons
