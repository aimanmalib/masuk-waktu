"""JAKIM client and cache, offline: recorded JAKIM answers stand in for the network."""

from datetime import date, datetime, time
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx
import pytest

from masuk_waktu.jakim import JakimClient, JakimError, JakimNoRecord, parse_day, plain, prayer_name
from masuk_waktu.jakim_cache import Cache, default_path
from masuk_waktu.settings import config

FIXTURES = Path(__file__).parent / "fixtures" / "jakim"
TZ = config("jakim")["timezone"]


def recorded(name: str) -> str:
    return (FIXTURES / f"{name}.json").read_text(encoding="utf-8")


class Clock:
    """Time that only moves when the client sleeps or the test says so."""

    def __init__(self, when: datetime):
        self.now = when.timestamp()
        self.slept: list[float] = []

    def __call__(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.slept.append(seconds)
        self.now += seconds


class Jakim:
    """A stand-in JAKIM that replays recorded answers and remembers what it was asked."""

    def __init__(self, answers: dict[tuple[str, str], str], status: int = 200):
        self.answers, self.status = answers, status
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        key = (request.url.params["zone"], request.url.params["period"])
        return httpx.Response(self.status, text=self.answers.get(key, recorded("no_record_XXX99")))


def local(*args) -> datetime:
    return datetime(*args, tzinfo=ZoneInfo(TZ))


@pytest.fixture
def clock():
    return Clock(local(2026, 12, 16, 10, 0))


@pytest.fixture
def jakim():
    return Jakim(
        {
            ("JHR02", "today"): recorded("today_JHR02"),
            ("JHR02", "week"): recorded("week_JHR02"),
            ("JHR02", "month"): recorded("month_JHR02"),
        }
    )


@pytest.fixture
def client(tmp_path, jakim, clock):
    return JakimClient(Cache(tmp_path / "cache.sqlite"), httpx.MockTransport(jakim), clock, clock.sleep)


def test_ok_answer_is_read_in_local_time(client, jakim):
    answer = client.fetch("jhr02")
    assert (answer.zone, answer.period, answer.no_record, answer.from_cache) == ("JHR02", "today", False, False)
    [day] = answer.days
    assert day.day == date(2026, 12, 16) and day.hijri == "1448-07-06"
    assert set(day.times) == set(config("jakim")["prayers"])
    assert day.times["maghrib"] == local(2026, 12, 16, 19, 3)
    assert day.times["maghrib"].utcoffset().total_seconds() == 8 * 3600
    assert answer.raw["prayerTime"][0]["dhuha"] == "07:27:00"  # fields the client does not name stay in the raw answer


@pytest.mark.parametrize("period", ["today", "week", "month"])
def test_html_entities_are_decoded_fresh_and_from_the_cache(client, period):
    fresh, kept = client.fetch("JHR02", period), client.fetch("JHR02", period)
    assert kept.from_cache and fresh.raw == kept.raw
    assert fresh.raw["bearing"] == "292\N{DEGREE SIGN} 54\N{PRIME} 30\N{DOUBLE PRIME}"


def test_entities_are_decoded_at_any_depth_and_other_values_stay():
    assert plain({"a": [{"b": "1&#176;"}, 2, None, True], "c": "R&amp;D"}) == {"a": [{"b": "1\N{DEGREE SIGN}"}, 2, None, True], "c": "R&D"}


def test_request_is_polite_and_complete(client, jakim):
    client.fetch("JHR02", "week")
    [request] = jakim.requests
    jakim_config = config("jakim")
    assert request.headers["user-agent"] == jakim_config["user_agent"]
    assert str(request.url).startswith(jakim_config["url"])
    assert dict(request.url.params) == {"r": jakim_config["route"], "period": "week", "zone": "JHR02"}


@pytest.mark.parametrize(("period", "count"), [("today", 1), ("week", 8), ("month", 31)])
def test_the_whole_period_comes_back(client, period, count):
    answer = client.fetch("JHR02", period)
    assert len(answer.days) == count == len(answer.raw["prayerTime"])
    assert [d.day for d in answer.days] == sorted(d.day for d in answer.days)


def test_no_record_with_http_200_is_detected(client):
    answer = client.fetch("XXX99")
    assert answer.no_record and answer.days == [] and answer.status == config("jakim")["status_no_record"]


def test_no_record_raises_only_when_strict(client):
    with pytest.raises(JakimNoRecord):
        client.fetch("XXX99", strict=True)


def test_no_record_is_not_cached(client, jakim):
    client.fetch("XXX99")
    client.fetch("XXX99")
    assert len(jakim.requests) == 2


def test_second_ask_is_a_cache_hit(client, jakim):
    first = client.fetch("JHR02")
    second = client.fetch("JHR02")
    assert len(jakim.requests) == 1
    assert second.from_cache and second.days == first.days


def test_cache_outlives_the_client(tmp_path, jakim, clock):
    path = tmp_path / "cache.sqlite"
    JakimClient(Cache(path), httpx.MockTransport(jakim), clock, clock.sleep).fetch("JHR02")
    again = JakimClient(Cache(path), httpx.MockTransport(jakim), clock, clock.sleep).fetch("JHR02")
    assert again.from_cache and len(jakim.requests) == 1


def test_today_expires_at_local_midnight(client, jakim, clock):
    client.fetch("JHR02")
    clock.now = local(2026, 12, 16, 23, 59).timestamp()
    assert client.fetch("JHR02").from_cache
    clock.now = local(2026, 12, 17, 0, 0).timestamp()
    assert not client.fetch("JHR02").from_cache
    assert len(jakim.requests) == 2


def test_month_is_kept_until_the_month_ends(client, jakim, clock):
    client.fetch("JHR02", "month")
    clock.now = local(2026, 12, 31, 23, 0).timestamp()
    assert client.fetch("JHR02", "month").from_cache
    clock.now = local(2027, 1, 1, 0, 0).timestamp()
    assert not client.fetch("JHR02", "month").from_cache
    assert len(jakim.requests) == 2


def test_requests_are_spaced_by_the_configured_interval(client, clock):
    interval = config("jakim")["min_interval_seconds"]
    for period in ("today", "week", "month"):
        client.fetch("JHR02", period)
    assert clock.slept == [pytest.approx(interval)] * 2


def test_cache_hits_do_not_wait(client, clock):
    for _ in range(3):
        client.fetch("JHR02")
    assert clock.slept == []


def test_pace_is_shared_by_clients_on_the_same_file(tmp_path, jakim, clock):
    path = tmp_path / "cache.sqlite"
    one = JakimClient(Cache(path), httpx.MockTransport(jakim), clock, clock.sleep)
    two = JakimClient(Cache(path), httpx.MockTransport(jakim), clock, clock.sleep)
    one.fetch("JHR02", "today")
    two.fetch("JHR02", "week")
    assert clock.slept == [pytest.approx(config("jakim")["min_interval_seconds"])]


def test_http_failure_is_a_jakim_error_and_not_cached(tmp_path, clock):
    down = Jakim({}, status=503)
    client = JakimClient(Cache(tmp_path / "c.sqlite"), httpx.MockTransport(down), clock, clock.sleep)
    with pytest.raises(JakimError):
        client.fetch("JHR02")
    with pytest.raises(JakimError):
        client.fetch("JHR02")
    assert len(down.requests) == 2


def test_unknown_status_and_broken_body_are_errors(tmp_path, clock):
    for body in ('{"status": "MAINTENANCE"}', "<html>busy</html>"):
        client = JakimClient(
            Cache(tmp_path / "c.sqlite"),
            httpx.MockTransport(lambda request, body=body: httpx.Response(200, text=body)),
            clock,
            clock.sleep,
        )
        with pytest.raises(JakimError):
            client.fetch("JHR02")


def test_unknown_period_is_refused_before_any_request(client, jakim):
    with pytest.raises(ValueError):
        client.fetch("JHR02", "decade")
    assert jakim.requests == []


def test_every_month_abbreviation_is_read():
    for number, names in config("jakim")["months"].items():
        for name in names:
            assert parse_day(f"05-{name}-2026") == date(2026, int(number), 5)
            assert parse_day(f"05-{name.upper()}-2026").month == int(number)
    with pytest.raises(JakimError):
        parse_day("05-Xyz-2026")


def test_prayer_names_come_from_config():
    prayers = config("jakim")["prayers"]
    assert prayer_name("fajr", "ms") == prayers["fajr"]["ms"]
    assert prayer_name("fajr", "en") == prayers["fajr"]["en"]


def test_cache_path_comes_from_the_environment(monkeypatch, tmp_path):
    variable = config("jakim")["cache_path_env"]
    monkeypatch.setenv(variable, str(tmp_path / "here.sqlite"))
    assert default_path() == tmp_path / "here.sqlite"
    monkeypatch.delenv(variable)
    assert default_path() == Path(config("jakim")["cache_path_default"]).expanduser()


def test_times_are_wall_clock_in_malaysia(client):
    day = client.fetch("JHR02").days[0]
    assert day.times["fajr"].timetz().replace(tzinfo=None) == time(5, 46)
