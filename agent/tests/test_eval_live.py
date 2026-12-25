"""H8 judging: rows written by scripts/h8_live.mjs are judged against JAKIM on the day they were asked (Malaysia time),
and the H8 section is rendered from the judged files only."""

import sys
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from eval import live  # noqa: E402
from masuk_waktu.jakim import JakimAnswer, PrayerDay  # noqa: E402

KL = ZoneInfo("Asia/Kuala_Lumpur")


class FakeJakim:
    """JAKIM's week for any zone: Maghrib 19:03 on 21 Dec 2026, 19:04 on 22 Dec."""

    def fetch(self, zone: str, period: str = "today", strict: bool = False, day: date | None = None) -> JakimAnswer:
        days = [PrayerDay(date(2026, 12, d), "", {"maghrib": datetime(2026, 12, d, 19, m, tzinfo=KL)})
                for d, m in ((21, 3), (22, 4))]
        return JakimAnswer(zone, period, "OK!", False, days, {}, False)


def row(answer: str | None, zone: str = "JHR02", asked_at: str = "2026-12-20T16:30:00.000Z", **over):
    base = {"case": "jb-maghrib-en", "engine": "webkit-iphone13", "asked_at": asked_at, "http": 200, "seconds": 3.2,
            "card_shown": True, "console_errors": [], "answer": answer, "trace_id": "a" * 32, "error": None,
            "card_zone": zone, "neurons": 80.5,
            "tool_calls": [{"name": "get_prayer_times", "arguments": {"zone": zone}, "status": "OK!", "error": None}]}
    return {**base, **over}


def test_asked_after_midnight_in_malaysia_is_judged_on_the_malaysian_day():
    # 16:30 UTC on 20 Dec is 00:30 on 21 Dec in Malaysia: today's Maghrib is the 21st's 19:03
    out = live.judged([row("Maghrib in Johor Bahru is at 7:03 pm.")], FakeJakim())
    assert out[0]["correct"] and out[0]["expected"] == "19:03" and out[0]["lang"] == "en"


def test_wrong_zone_and_refusals_fail():
    wrong, budget = live.judged([row("7:03 pm", zone="JHR01"), row(None, error="budget", tool_calls=[])], FakeJakim())
    assert (wrong["correct"], wrong["failure"]) == (False, "wrong_zone_valid")
    assert (budget["correct"], budget["failure"]) == (False, "error")


def test_a_row_with_other_fields_is_rejected():
    bad = row("7:03 pm")
    del bad["console_errors"]
    with pytest.raises(ValueError):
        live.judged([bad], FakeJakim())


def test_section_counts_each_view_apart():
    rows = live.judged([row("7:03 pm"), row("7:03 pm", engine="chromium-1440", seconds=9.0, console_errors=["x"])],
                       FakeJakim())
    text = live.render({"h8-202612201630": rows})
    assert "| `h8-202612201630` | webkit-iphone13 | 1/1 | none | 0 / 1 | 3.2 / 3.2 | 1 | 0 | 0 | 80.5 |" in text
    assert "| `h8-202612201630` | chromium-1440 | 1/1 | none | 0 / 1 | 9.0 / 9.0 | 1 | 1 | 0 | 80.5 |" in text
    assert live.render({}).endswith("No live run yet.\n" + live.END)


def test_committed_section_is_current():
    assert live.main(["--check"]) == 0
