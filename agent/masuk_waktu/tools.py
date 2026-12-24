"""The tools each agent version may call.

Versions 1 and 2 share one tool that passes JAKIM's whole answer back, "no record" included. Version 3 must name the
place first (`find_zone`); its `get_prayer_times` takes only a zone that lookup returned and gives back one day's row.
Version 3.1's `find_zone` answers a place with several zones with a short list to ask about, not every zone's full text.
"""

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Literal

from pydantic_ai import ModelRetry, RunContext, Tool
from pydantic_core import to_json

from .grounding import readings
from .jakim import JakimAnswer, JakimClient, JakimError, PrayerDay
from .observability import annotate
from .run import Run
from .settings import config
from .zones import ZoneResult, places_to_ask, zones
from .zones import find_zone as resolve


@dataclass(frozen=True)
class Deps:
    run: Run
    jakim: JakimClient
    resolved: set[str] = field(default_factory=set)  # zone codes find_zone returned as found
    grounded: set[tuple[int, int]] = field(default_factory=set)  # every (hour, minute) JAKIM returned this run
    language: str | None = None  # the language to answer in, when known


def get_prayer_times(
    ctx: RunContext[Deps], zone: str, period: Literal["today", "week", "month", "year"]
) -> dict[str, Any]:
    """Get official JAKIM prayer times for a Malaysian zone.

    Args:
        zone: JAKIM zone code, for example SGR01
        period: How many days to return
    """
    with ctx.deps.run.tool("get_prayer_times", {"zone": zone, "period": period}) as call:
        code = zone.strip().upper()
        annotate({"zone.code": code, "zone.official": code in zones(), "zone.resolved_by": "model"})
        answer = ctx.deps.jakim.fetch(zone, period)
        call.status, call.payload_bytes = answer.status, len(to_json(answer.raw))
        annotate({"jakim.status": call.status, "jakim.payload_bytes": call.payload_bytes})
        ctx.deps.run.keep(answer)
        return answer.raw


def _look_up(ctx: RunContext[Deps], place: str, shape: Callable[[ZoneResult], dict[str, Any]]) -> dict[str, Any]:
    with ctx.deps.run.tool("find_zone", {"place": place}) as call:
        result = resolve(place)
        if result.status == "found" and result.code:
            ctx.deps.resolved.add(result.code)
        reply = shape(result)
        call.status, call.payload_bytes = result.status, len(to_json(reply))
        annotate({"zone.query": place, "zone.status": result.status, "zone.code": result.code, "zone.match": result.match})
        return reply


def find_zone(ctx: RunContext[Deps], place: str) -> dict[str, Any]:
    """Find the JAKIM zone for a place in Malaysia.

    Args:
        place: The place name as the user wrote it, for example Johor Bahru
    """
    return _look_up(ctx, place, ZoneResult.to_dict)


def find_zone_or_places(ctx: RunContext[Deps], place: str) -> dict[str, Any]:
    """Find the JAKIM zone for a place in Malaysia.

    Args:
        place: The place name as the user wrote it, for example Johor Bahru
    """

    def short(result: ZoneResult) -> dict[str, Any]:
        reply = result.to_dict()
        if reply.pop("candidates", None):
            reply["ask_about"] = places_to_ask(result)
        return reply

    return _look_up(ctx, place, short)


def _period_answer(jakim: JakimClient, zone: str, day: date) -> tuple[JakimAnswer | None, PrayerDay | None]:
    """The first JAKIM period (order from `day_periods` in jakim.json) whose answer holds `day`.

    A period that fails or has no row for the day is passed over for the next. When none holds it: the last error is
    raised if any period failed (the span stays red), else the last answer comes back with no row (not published yet).
    """
    today = jakim.now().date()
    order = config("jakim")["day_periods"]
    kind = "today" if day == today else "this_month" if (day.year, day.month) == (today.year, today.month) else "later"
    answer, failure = None, None
    for period in order[kind]:
        try:
            answer = jakim.fetch(zone, period, strict=True, day=day)
        except JakimError as error:
            failure = error
            continue
        row = next((row for row in answer.days if row.day == day), None)
        if row:
            return answer, row
    if failure is not None:
        raise failure
    return answer, None


def day_reply(code: str, row: PrayerDay) -> dict[str, Any]:
    """What version 3's model reads back: one zone, one day, HH:MM (`v3_payload_max_bytes` in agent.json)."""
    return {
        "zone": code,
        "date": row.day.isoformat(),
        "hijri": row.hijri,
        "times": {key: f"{time:%H:%M}" for key, time in row.times.items()},
    }


def get_day_times(ctx: RunContext[Deps], zone: str, date: date) -> dict[str, Any]:
    """Get official JAKIM prayer times for one zone on one day.

    Args:
        zone: The zone code find_zone returned
        date: The day asked about, as YYYY-MM-DD
    """
    with ctx.deps.run.tool("get_prayer_times", {"zone": zone, "date": date.isoformat()}) as call:
        code = zone.strip().upper()
        annotate({"zone.code": code, "zone.official": code in zones(), "zone.resolved_by": "find_zone"})
        if code not in zones():
            raise ModelRetry(f"{zone!r} is not a JAKIM zone code. Call find_zone with the place name.")
        if code not in ctx.deps.resolved:
            raise ModelRetry(f"Call find_zone for the place first; {code} has not been found for this question.")
        today, reach = ctx.deps.jakim.now().date(), config("agent")["date_range_days"]
        if not 0 <= (date - today).days <= reach:
            raise ModelRetry(f"Ask for a date from {today.isoformat()} up to {reach} days later.")
        answer, row = _period_answer(ctx.deps.jakim, code, date)
        call.status = answer.status if answer else None
        if answer is None or row is None:
            raise ModelRetry(f"JAKIM has not published {date.isoformat()} yet; tell the user so and give no time.")
        reply = day_reply(code, row)
        call.payload_bytes = len(to_json(reply))
        annotate({"jakim.status": call.status, "jakim.payload_bytes": call.payload_bytes})
        ctx.deps.grounded.update(readings(row.times.values()))
        ctx.deps.run.keep(answer, row)
        return reply


TOOLS: dict[str, list[Tool[Deps]]] = {
    "v1": [Tool(get_prayer_times)],
    "v2": [Tool(get_prayer_times)],
    "v3": [Tool(find_zone), Tool(get_day_times, name="get_prayer_times")],
    "v3.1": [Tool(find_zone_or_places, name="find_zone"), Tool(get_day_times, name="get_prayer_times")],
}
