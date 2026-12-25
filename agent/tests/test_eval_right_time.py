"""The evaluator's own reading of JAKIM: the right time comes from the first period that answers and holds the day."""

import sys
from datetime import date, datetime
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from eval.judge import right_time  # noqa: E402
from masuk_waktu.jakim import JakimError, local_tz  # noqa: E402
from test_jakim_fallback import Jakim, body, client  # noqa: E402


@pytest.mark.parametrize("up, asked", [
    (("month", "duration"), ["week", "month"]),
    (("duration",), ["week", "month", "duration"]),
])
def test_the_evaluators_right_time_does_not_hang_on_the_week_either(tmp_path, up, asked):
    # The canary of 25 Dec 2026 stopped before its first question: it read the right time from `week` and nothing else.
    bodies = {"month": body("month_JHR02.json"), "duration": body("duration_JHR02_2027-01-01.json")}
    jakim = Jakim({period: (200, bodies[period]) for period in up})
    new_year = "duration" in asked
    when = datetime(2026, 12, 31 if new_year else 16, 8, 10, tzinfo=local_tz())
    case = {"expected_zone": "JHR02", "prayer": "maghrib", "day_offset": 1}
    right = right_time(case, client(tmp_path, jakim, when), when.date())
    assert right.day == (date(2027, 1, 1) if new_year else date(2026, 12, 17))
    assert jakim.periods() == asked


def test_no_period_left_is_jakims_error(tmp_path):
    when = datetime(2026, 12, 25, 8, 10, tzinfo=local_tz())
    with pytest.raises(JakimError):
        right_time({"expected_zone": "JHR02", "prayer": "maghrib", "day_offset": 1}, client(tmp_path, Jakim({}), when), when.date())
