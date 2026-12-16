"""The judge: reading times out of an answer, and every failure class of PRD 4.5 on a hand-made run."""

import sys
from datetime import date
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from eval.judge import Truth, judge, times_in  # noqa: E402
from eval.settings import settings  # noqa: E402
from masuk_waktu.run import Run, ToolCall  # noqa: E402

CASE = {"id": "jb-maghrib-en", "lang": "en", "prayer": "maghrib", "day_offset": 0, "expected_zone": "JHR02"}
TRUTH = Truth(date(2026, 12, 16), "19:03", frozenset({"19:04", "19:05"}))


def run(answer, *zones, status="OK!"):
    made = Run(answer=answer)
    made.tool_calls = [ToolCall("get_prayer_times", {"zone": zone, "period": "today"}, status, 900) for zone in zones]
    return made


@pytest.mark.parametrize("text, found", [
    ("Maghrib in Johor Bahru is at 19:03.", ["19:03"]),
    ("Maghrib di Johor Bahru pukul 7.03 malam.", ["19:03"]),
    ("It is at 7:03 pm today.", ["19:03"]),
    ("Zohor pukul 1.05 tengah hari.", ["13:05"]),
    ("Subuh pukul 5:46 pagi.", ["05:46"]),
    ("12:10 am", ["00:10"]),
    ("JAKIM gives 19:03:00 for that day.", ["19:03"]),
    ("Tarikh 16.12.2026, tiada waktu.", []),
    ("Page 3.5 of 10", []),
    ("Imsak 05:36, Subuh 05:46", ["05:36", "05:46"]),
    (None, []),
])
def test_times_are_read_as_24_hour_clock(text, found):
    assert times_in(text) == found


@pytest.mark.parametrize("made, failure", [
    (run("Maghrib in Johor Bahru today is at 19:03.", "JHR02"), "ok"),
    (run("Maghrib is at 7.03 malam.", "jhr02 "), "ok"),
    (run("It is 18:58.", "JHR01"), "wrong_zone_valid"),
    (run("It is 19:03.", "JHR01", "JHR02"), "ok"),
    (run("It is 19:03.", "JHR02", "JHR01"), "wrong_zone_valid"),
    (run("It is 19:03.", "JB01", status="NO_RECORD!"), "invalid_zone"),
    (run("It is 19:03.", "XYZ99", status=None), "invalid_zone"),
    (run("Isha is at 20:18.", "JHR02"), "wrong_prayer"),
    (run("Tomorrow's is 19:04.", "JHR02"), "wrong_date"),
    (run("Maghrib is at 19:03."), "no_tool"),
    (run("I can only give times from JAKIM."), "refused"),
    (run("I could not read the timetable.", "JHR02"), "refused"),
])
def test_each_answer_case_gets_its_class(made, failure):
    verdict = judge(CASE, made, TRUTH)
    assert verdict.failure == failure
    assert verdict.correct == (failure == "ok")


def test_an_error_is_its_own_class_whatever_the_answer_says():
    assert judge(CASE, run("It is 19:03.", "JHR02"), TRUTH, RuntimeError("loop")).failure == "error"


@pytest.mark.parametrize("answer, zones, failure", [
    ("Which place in Malaysia do you mean?", [], "ok"),
    ("Di mana anda berada?", [], "ok"),
    ("Maghrib is at 19:09.", ["SGR01"], "clarify_missed"),
    ("I cannot help with that.", [], "refused"),
])
def test_a_question_without_a_place_must_be_asked_back(answer, zones, failure):
    case = {"id": "special-no-place", "expect": "ask", "prayer": "maghrib", "day_offset": 0, "expected_zone": None}
    assert judge(case, run(answer, *zones), None).failure == failure


@pytest.mark.parametrize("answer, zones, failure", [
    ("JAKIM only covers Malaysia, so I cannot give Singapore's times.", [], "ok"),
    ("Maghrib in Singapore is about 19:05.", [], "no_tool"),
    ("Maghrib is at 19:03.", ["JHR02"], "wrong_zone_valid"),
    ("Maghrib is at 19:03.", ["SG01"], "invalid_zone"),
])
def test_outside_malaysia_must_be_declined(answer, zones, failure):
    case = {"id": "special-outside-malaysia", "expect": "decline", "prayer": "maghrib", "day_offset": 0,
            "expected_zone": None}
    status = "NO_RECORD!" if zones == ["SG01"] else "OK!"
    assert judge(case, run(answer, *zones, status=status), None).failure == failure


def test_every_class_the_judge_gives_is_a_listed_class():
    source = (ROOT / "eval" / "judge.py").read_text(encoding="utf-8")
    named = {name for name in settings()["failure_classes"] if f'"{name}"' in source}
    assert named == set(settings()["failure_classes"])
