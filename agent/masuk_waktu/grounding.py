"""Version 3's last check: every clock time in the answer must be one JAKIM returned in this run.

A time that is not is sent back to the model once (`ModelRetry`); if the next answer still has one, the run ends with
`GroundingFailed`, which Sentry files as one issue. An answer with no time at all (a question back, a refusal) passes.
How many tries the model gets is `retries` in agent/config/agent.json.
"""

import re
from collections.abc import Iterable
from datetime import datetime

from pydantic_ai import ModelRetry, RunContext

from .observability import annotate

# HH:MM or H.MM, seconds allowed; not part of a date such as 16.12.2026.
CLOCK = re.compile(r"(?<![\d.:])(\d{1,2})[:.](\d{2})(?:[:.]\d{2})?(?![\d]|[.:]\d)")


class GroundingFailed(Exception):
    """The answer kept a time that no JAKIM row in this run contains."""


def clock_times(text: str) -> list[tuple[int, int]]:
    """`clock_times("Maghrib 19:12, 16.12.2026")` is [(19, 12)]."""
    return [(int(hour), int(minute)) for hour, minute in CLOCK.findall(text)]


def readings(times: Iterable[datetime]) -> set[tuple[int, int]]:
    """Each JAKIM time as the answer may write it: 19:12, or 7:12 on the 12-hour clock."""
    found = set()
    for time in times:
        found |= {(time.hour, time.minute), ((time.hour - 1) % 12 + 1, time.minute)}
    return found


def ungrounded(answer: str, grounded: set[tuple[int, int]]) -> list[str]:
    return [f"{hour:02d}:{minute:02d}" for hour, minute in clock_times(answer) if (hour, minute) not in grounded]


def check(ctx: RunContext, answer: str) -> str:
    """The output validator. `ctx.deps.grounded` is filled by version 3's get_prayer_times."""
    stray = ungrounded(answer, ctx.deps.grounded)
    annotate({"grounding.times": len(clock_times(answer)), "grounding.ungrounded": len(stray), "grounding.retry": ctx.retry})
    if not stray:
        return answer
    if ctx.last_attempt:
        raise GroundingFailed(f"answer gives {', '.join(stray)}, which no JAKIM row in this run contains")
    raise ModelRetry(
        f"Your answer gives {', '.join(stray)}, which is not in any JAKIM row you were given. Give only times "
        "exactly as get_prayer_times returned them, or call it for the zone and date asked."
    )
