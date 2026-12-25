"""Verdict on one answer: right or not, and if not, which kind of wrong (PRD 4.5).

The truth is JAKIM's own timetable for the expected zone, read by the evaluator and not taken from the agent's tool calls.
An answer is right when a time in it is JAKIM's time for the prayer and day asked, and the agent's last
`get_prayer_times` call was for the expected zone. Questions that should be asked back, or declined, are right when
the answer gives no time (and, when asked back, puts a question).
"""

import re
from dataclasses import dataclass
from datetime import date
from typing import Any

from masuk_waktu.jakim import JakimAnswer, JakimClient, JakimError
from masuk_waktu.run import Run
from masuk_waktu.zones import zones

from .settings import settings

CLOCK = re.compile(r"(?<![\d.:])(\d{1,2})[:.](\d{2})(?:[:.]\d{2})?(?![.:]?\d)")


@dataclass(frozen=True)
class Truth:
    """What JAKIM says for one case: the time asked for, and the same prayer on the other days it returned."""

    day: date
    time: str
    other_days: frozenset[str]


@dataclass(frozen=True)
class Verdict:
    correct: bool
    failure: str


def truth(case: dict[str, Any], answer: JakimAnswer, today: date) -> Truth:
    """`answer` is JAKIM's answer for the case's expected zone over a period that holds the day asked."""
    wanted = date.fromordinal(today.toordinal() + case["day_offset"])
    found = {day.day: day.times[case["prayer"]].strftime("%H:%M") for day in answer.days}
    if wanted not in found:
        raise JakimError(f"JAKIM's {answer.period} answer for {answer.zone} has no {wanted}")
    return Truth(wanted, found[wanted], frozenset(time for day, time in found.items() if day != wanted) - {found[wanted]})


def right_time(case: dict[str, Any], jakim: JakimClient, today: date) -> Truth:
    """JAKIM's time for the case, from the first of `truth_periods` that answers and holds the day asked."""
    wanted, failure = date.fromordinal(today.toordinal() + case["day_offset"]), None
    for period in settings()["truth_periods"]:
        try:
            return truth(case, jakim.fetch(case["expected_zone"], period, day=wanted), today)
        except JakimError as error:
            failure = error
    raise failure


def _suffix(rest: str, words: list[str]) -> bool:
    rest = rest.lstrip().lower()
    return any(rest.startswith(word) and not rest[len(word):len(word) + 1].isalpha() for word in words)


def times_in(text: str | None) -> list[str]:
    """Every clock time in `text` as 24-hour HH:MM: "7.03 malam" and "7:03 pm" are both "19:03"."""
    clock = settings()["clock"]
    found = []
    for match in CLOCK.finditer(text or ""):
        hour, minute = int(match[1]), int(match[2])
        if hour > 23 or minute > 59:
            continue
        rest = text[match.end():match.end() + 16]
        if hour < 12 and _suffix(rest, clock["afternoon"]):
            hour += 12
        elif hour == 12 and _suffix(rest, clock["morning"]):
            hour = 0
        found.append(f"{hour:02d}:{minute:02d}")
    return found


def _asks(text: str | None) -> bool:
    return any(marker in (text or "") for marker in settings()["ask_markers"])


def _last_zone(run: Run) -> tuple[str, str | None] | None:
    """Zone and JAKIM status of the last prayer-time call, or None when there was none."""
    calls = [call for call in run.tool_calls if call.name == settings()["tool_name"]]
    if not calls:
        return None
    return str(calls[-1].arguments.get("zone", "")).strip().upper(), calls[-1].status


def _zone_failure(run: Run, expected_zone: str | None) -> str | None:
    """The failure the tool calls alone show, or None when the last call was for the expected zone."""
    last = _last_zone(run)
    if last is None:
        return "no_tool"
    code, status = last
    if code not in zones() or status == "NO_RECORD!":
        return "invalid_zone"
    if code != expected_zone:
        return "wrong_zone_valid"
    return None


def judge(case: dict[str, Any], run: Run, answer_truth: Truth | None, error: BaseException | None = None) -> Verdict:
    """The verdict for one case. `answer_truth` is needed only when the case expects an answer."""
    if error is not None:
        return Verdict(False, "error")
    expect = case.get("expect", "answer")
    given = times_in(run.answer)
    if expect != "answer":
        if not given and (expect == "decline" or _asks(run.answer)):
            return Verdict(True, "ok")
        if not given:
            return Verdict(False, "refused")
        if expect == "ask":
            return Verdict(False, "clarify_missed")
        return Verdict(False, _zone_failure(run, case.get("expected_zone")) or "wrong_zone_valid")
    zone_failure = _zone_failure(run, case["expected_zone"])
    if zone_failure == "no_tool" and not given:
        return Verdict(False, "refused")
    if zone_failure:
        return Verdict(False, zone_failure)
    if answer_truth is None:
        raise ValueError(f"case {case['id']} expects an answer but no truth was read")
    if answer_truth.time in given:
        return Verdict(True, "ok")
    if not given:
        return Verdict(False, "refused")
    if answer_truth.other_days & set(given):
        return Verdict(False, "wrong_date")
    return Verdict(False, "wrong_prayer")
