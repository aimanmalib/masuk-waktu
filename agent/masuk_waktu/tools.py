"""The tools each agent version may call."""

from dataclasses import dataclass
from typing import Any, Literal

from pydantic_ai import RunContext, Tool
from pydantic_core import to_json

from .jakim import JakimClient
from .observability import annotate
from .run import Run
from .zones import zones


@dataclass(frozen=True)
class Deps:
    run: Run
    jakim: JakimClient


def get_prayer_times(
    ctx: RunContext[Deps], zone: str, period: Literal["today", "week", "month", "year"]
) -> dict[str, Any]:
    """Get official JAKIM prayer times for a Malaysian zone.

    Args:
        zone: JAKIM zone code, for example SGR01
        period: How many days to return
    """
    call = ctx.deps.run.start_tool("get_prayer_times", {"zone": zone, "period": period})
    code = zone.strip().upper()
    annotate({"zone.code": code, "zone.official": code in zones(), "zone.resolved_by": "model"})
    answer = ctx.deps.jakim.fetch(zone, period)
    call.status, call.payload_bytes = answer.status, len(to_json(answer.raw))
    annotate({"jakim.status": call.status, "jakim.payload_bytes": call.payload_bytes})
    ctx.deps.run.keep(answer)
    return answer.raw


TOOLS: dict[str, list[Tool[Deps]]] = {"v1": [Tool(get_prayer_times)]}
