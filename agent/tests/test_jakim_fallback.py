"""Version 3's one-day lookup when a JAKIM period is down (JG1a).

On 25 Dec 2026 JAKIM answered `period=week` with HTTP 500 for every zone, while `month`, `today` and `duration` answered
200, and every question about tomorrow failed. The fixtures here are JAKIM's raw bodies from that morning, fetched with
the product's user agent a few seconds apart: `week_500_JHR02.html` (the 500 page), and `duration_JHR02_<day>.json`
(POST `datestart` = `dateend` = that day).
"""

from datetime import date, datetime
from pathlib import Path
from urllib.parse import parse_qs

import httpx
import pytest

from masuk_waktu.jakim import JakimClient, JakimError, local_tz
from masuk_waktu.jakim_cache import Cache
from masuk_waktu.settings import config
from masuk_waktu.tools import _period_answer

FIXTURES = Path(__file__).parent / "fixtures" / "jakim"
DOWN = (FIXTURES / "week_500_JHR02.html").read_text(encoding="utf-8")


def body(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


class Jakim:
    """Answers each period from `answers` (status, body); a period not listed answers like `week` that morning."""

    def __init__(self, answers: dict[str, tuple[int, str]]):
        self.answers = answers
        self.asked: list[tuple[str, str, dict[str, list[str]]]] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        period = request.url.params["period"]
        form = parse_qs(request.content.decode()) if request.content else {}
        self.asked.append((request.method, period, form))
        status, text = self.answers.get(period, (500, DOWN))
        return httpx.Response(status, text=text)

    def periods(self) -> list[str]:
        return [period for _, period, _ in self.asked]


def client(tmp_path, jakim: Jakim, when: datetime) -> JakimClient:
    return JakimClient(Cache(tmp_path / "cache.sqlite"), httpx.MockTransport(jakim), when.timestamp, lambda _: None)


NEW_YEARS_EVE = datetime(2026, 12, 31, 21, 0, tzinfo=local_tz())
NEW_YEARS_DAY = datetime(2027, 1, 1, 9, 0, tzinfo=local_tz())


def test_tomorrow_in_another_year_is_read_by_duration_while_week_is_down(tmp_path):
    jakim = Jakim({"duration": (200, body("duration_JHR02_2027-01-01.json"))})
    answer, row = _period_answer(client(tmp_path, jakim, NEW_YEARS_EVE), "JHR02", date(2027, 1, 1))
    assert row.day == date(2027, 1, 1) and f"{row.times['maghrib']:%H:%M}" == "19:10"
    assert answer.period == "duration" and jakim.periods() == ["duration"]
    method, _, form = jakim.asked[0]
    assert method == config("jakim")["duration"]["method"]
    shape = config("jakim")["duration"]
    assert form == {shape["start_field"]: ["2027-01-01"], shape["end_field"]: ["2027-01-01"]}


def test_the_furthest_day_allowed_is_read_the_same_way(tmp_path):
    reach = config("agent")["date_range_days"]
    day = date.fromordinal(NEW_YEARS_EVE.date().toordinal() + reach)
    assert day == date(2027, 1, 31)  # the fixture's day: date_range_days is still 31
    jakim = Jakim({"duration": (200, body("duration_JHR02_2027-01-31.json"))})
    _, row = _period_answer(client(tmp_path, jakim, NEW_YEARS_EVE), "JHR02", day)
    assert row.day == day and f"{row.times['fajr']:%H:%M}" == "06:06"


def test_today_falls_back_to_duration_when_today_fails(tmp_path):
    jakim = Jakim({"duration": (200, body("duration_JHR02_2027-01-01.json"))})
    _, row = _period_answer(client(tmp_path, jakim, NEW_YEARS_DAY), "JHR02", date(2027, 1, 1))
    assert row.day == date(2027, 1, 1) and jakim.periods() == ["today", "duration"]


def test_a_later_day_this_month_is_read_from_month_and_week_is_not_asked(tmp_path):
    jakim = Jakim({"month": (200, body("month_JHR02.json"))})
    when = datetime(2026, 12, 16, 10, 0, tzinfo=local_tz())
    answer, row = _period_answer(client(tmp_path, jakim, when), "JHR02", date(2026, 12, 17))
    assert row.day == date(2026, 12, 17) and answer.period == "month" and jakim.periods() == ["month"]


def test_month_down_then_duration_then_week(tmp_path):
    jakim = Jakim({"duration": (200, '{"status": "MAINTENANCE"}'), "week": (200, body("week_JHR02.json"))})
    when = datetime(2026, 12, 16, 10, 0, tzinfo=local_tz())
    _, row = _period_answer(client(tmp_path, jakim, when), "JHR02", date(2026, 12, 17))
    assert row.day == date(2026, 12, 17) and jakim.periods() == ["month", "duration", "week"]


def test_every_period_failing_raises_the_last_error(tmp_path):
    jakim = Jakim({"duration": (200, '{"status": "MAINTENANCE"}')})
    with pytest.raises(JakimError, match="could not be read"):
        _period_answer(client(tmp_path, jakim, NEW_YEARS_EVE), "JHR02", date(2027, 1, 1))
    assert jakim.periods() == ["duration", "week"]


def test_a_day_no_period_holds_comes_back_without_a_row(tmp_path):
    jakim = Jakim({"duration": (200, body("duration_JHR02_2027-01-01.json")), "week": (200, body("week_JHR02.json"))})
    answer, row = _period_answer(client(tmp_path, jakim, NEW_YEARS_EVE), "JHR02", date(2027, 1, 2))
    assert row is None and answer.period == "week"  # both answered, neither holds the day: not published yet


def test_a_failure_among_answers_without_the_day_is_still_raised(tmp_path):
    jakim = Jakim({"duration": (200, body("duration_JHR02_2027-01-01.json"))})
    with pytest.raises(JakimError):
        _period_answer(client(tmp_path, jakim, NEW_YEARS_EVE), "JHR02", date(2027, 1, 2))


def test_duration_is_cached_under_the_day_asked_for(tmp_path):
    jakim = Jakim({"duration": (200, body("duration_JHR02_2027-01-01.json"))})
    reader = client(tmp_path, jakim, NEW_YEARS_EVE)
    first = reader.fetch("JHR02", "duration", day=date(2027, 1, 1))
    again = reader.fetch("JHR02", "duration", day=date(2027, 1, 1))
    assert (first.from_cache, again.from_cache) == (False, True) and len(jakim.asked) == 1
    reader.fetch("JHR02", "duration", day=date(2027, 1, 31))
    assert len(jakim.asked) == 2


def test_the_500_page_is_an_error_and_is_not_cached(tmp_path):
    jakim = Jakim({})
    reader = client(tmp_path, jakim, NEW_YEARS_EVE)
    for _ in range(2):
        with pytest.raises(JakimError):
            reader.fetch("JHR02", "week")
    assert jakim.periods() == ["week", "week"]


def test_versions_1_and_2_cannot_ask_for_duration():
    jakim = config("jakim")
    assert not set(jakim["day_only_periods"]) & set(jakim["periods"])
