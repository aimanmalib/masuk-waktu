"""JAKIM e-Solat client: one zone, one period, the whole answer, from the cache when it is still valid.

Address, user agent, pace, timeout, cache rules, month names and prayer names all come from agent/config/jakim.json.
JAKIM answers an unknown zone with HTTP 200 and status "NO_RECORD!"; every answer says whether that happened, and only
a caller that asks for it (`strict=True`, version 3) gets `JakimNoRecord` raised. The `duration` period (version 3's
one-day lookup only) is a POST for a single day, filed in the cache under the day asked for.
"""

import html
import json
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any
from zoneinfo import ZoneInfo

import httpx

from .jakim_cache import Cache, expires, key_day, wait_for_slot
from .settings import config


class JakimError(Exception):
    """JAKIM could not be read, or answered in a shape this client does not know."""


class JakimNoRecord(JakimError):
    """JAKIM answered, but has no prayer times for this zone and period."""


def local_tz() -> ZoneInfo:
    return ZoneInfo(config("jakim")["timezone"])


def prayer_name(key: str, lang: str) -> str:
    """`prayer_name("fajr", "ms")` is "Subuh"."""
    return config("jakim")["prayers"][key][lang]


def parse_day(text: str) -> date:
    """JAKIM writes dates as "16-Dis-2026": Malay month abbreviations, English ones accepted too."""
    months = {name.lower(): int(number) for number, names in config("jakim")["months"].items() for name in names}
    try:
        day, month, year = text.split("-")
        return date(int(year), months[month.lower()], int(day))
    except (ValueError, KeyError) as error:
        raise JakimError(f"unreadable date {text!r}") from error


@dataclass(frozen=True)
class PrayerDay:
    day: date
    hijri: str
    times: dict[str, datetime]  # key from jakim.json "prayers" -> local time


@dataclass(frozen=True)
class JakimAnswer:
    zone: str
    period: str
    status: str
    no_record: bool
    days: list[PrayerDay]
    raw: dict[str, Any]
    from_cache: bool


def plain(value: Any) -> Any:
    """JAKIM writes the degree and minute signs of its `bearing` as HTML entities; the model and Sentry get the signs."""
    if isinstance(value, str):
        return html.unescape(value)
    if isinstance(value, list):
        return [plain(item) for item in value]
    if isinstance(value, dict):
        return {key: plain(item) for key, item in value.items()}
    return value


def parse_answer(body: str, zone: str, period: str, from_cache: bool) -> JakimAnswer:
    jakim = config("jakim")
    try:
        raw = plain(json.loads(body))
        status = raw["status"]
    except (ValueError, KeyError, TypeError) as error:
        raise JakimError("JAKIM's answer is not the expected JSON") from error
    if status == jakim["status_no_record"]:
        return JakimAnswer(zone, period, status, True, [], raw, from_cache)
    if status != jakim["status_ok"]:
        raise JakimError(f"JAKIM status {status!r}")
    tz = local_tz()
    days = []
    for row in raw.get("prayerTime") or []:
        day = parse_day(row["date"])
        times = {}
        for key in jakim["prayers"]:
            try:
                clock = datetime.strptime(row[key], jakim["time_format"]).time()
            except (KeyError, ValueError) as error:
                raise JakimError(f"unreadable {key} time on {row.get('date')!r}") from error
            times[key] = datetime.combine(day, clock, tz)
        days.append(PrayerDay(day, row.get("hijri", ""), times))
    return JakimAnswer(zone, period, status, False, days, raw, from_cache)


class JakimClient:
    """Reads JAKIM through the cache, never faster than the configured pace."""

    def __init__(
        self,
        cache: Cache | None = None,
        transport: httpx.BaseTransport | None = None,
        clock: Callable[[], float] = time.time,
        sleep: Callable[[float], None] = time.sleep,
    ):
        jakim = config("jakim")
        self.cache = cache or Cache()
        self.clock, self.sleep = clock, sleep
        self.http = httpx.Client(
            transport=transport,
            timeout=jakim["timeout_seconds"],
            headers={"User-Agent": jakim["user_agent"]},
        )

    def now(self) -> datetime:
        return datetime.fromtimestamp(self.clock(), local_tz())

    def fetch(self, zone: str, period: str = "today", strict: bool = False, day: date | None = None) -> JakimAnswer:
        """The full answer for `period` as JAKIM gives it. `strict` turns "no record" into `JakimNoRecord`.

        `day` is read only by the `duration` period: the one day to ask for (today when not given).
        """
        jakim = config("jakim")
        allowed = [*jakim["periods"], *jakim["day_only_periods"]]
        if period not in allowed:
            raise ValueError(f"period must be one of {allowed}, not {period!r}")
        zone = zone.strip().upper()
        now = self.now()
        single = period in jakim["day_only_periods"]
        filed = (day or now.date()) if single else key_day(period, now.date())
        body = self.cache.get(zone, period, filed, now.timestamp())
        if body is not None:
            answer = parse_answer(body, zone, period, True)
        else:
            answer = self._download(zone, period, filed, now, single)
        if answer.no_record and strict:
            raise JakimNoRecord(f"JAKIM has no record for zone {zone!r}, period {period!r}")
        return answer

    def _download(self, zone: str, period: str, day: date, now: datetime, single: bool) -> JakimAnswer:
        jakim = config("jakim")
        params = {"r": jakim["route"], "period": period, "zone": zone}
        wait_for_slot(self.cache, self.clock, self.sleep)
        try:
            if single:
                shape = jakim["duration"]
                when = day.strftime(shape["date_format"])
                form = {shape["start_field"]: when, shape["end_field"]: when}
                response = self.http.request(shape["method"], jakim["url"], params=params, data=form)
            else:
                response = self.http.get(jakim["url"], params=params)
            response.raise_for_status()
        except httpx.HTTPError as error:
            raise JakimError(f"JAKIM could not be read: {error}") from error
        answer = parse_answer(response.text, zone, period, False)
        if not answer.no_record:
            self.cache.put(zone, period, day, response.text, now.timestamp(), expires(period, now).timestamp())
        return answer

    def close(self) -> None:
        self.http.close()
