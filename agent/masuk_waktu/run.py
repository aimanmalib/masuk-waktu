"""What one question did: the record the web page, the evaluator and Sentry all read the same numbers from."""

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


@dataclass
class Run:
    """Filled in while the agent works, so a run that fails still shows how far it got."""

    tool_calls: list[ToolCall] = field(default_factory=list)
    model_calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    neurons: float = 0
    latency_ms: int = 0
    answer: str | None = None
    zone: str | None = None
    day: PrayerDay | None = None

    def start_tool(self, name: str, arguments: dict[str, Any]) -> ToolCall:
        call = ToolCall(name, arguments)
        self.tool_calls.append(call)
        limit = config("agent")["max_tool_calls"]
        if len(self.tool_calls) > limit:
            raise ToolBudgetExceeded(f"more than {limit} tool calls for one question")
        return call

    def keep(self, answer: JakimAnswer, day: PrayerDay | None = None) -> None:
        """Remembers the last good JAKIM row for the answer card: `day` when the tool picked one, else the only day in
        the answer. Several days and no pick leave no single row to show."""
        if not answer.no_record:
            self.zone, self.day = answer.zone, day or (answer.days[0] if len(answer.days) == 1 else None)

    def add_usage(self, input_tokens: int, output_tokens: int, neurons: float) -> None:
        self.model_calls += 1
        self.input_tokens += input_tokens
        self.output_tokens += output_tokens
        self.neurons += neurons
