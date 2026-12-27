"""eval/unsourced.py: a time with no timetable behind it, found without the verdict or the expected zone."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from eval import unsourced  # noqa: E402


def row(answer="Maghrib 19:30.", *statuses, version="v1", lang="ms", failure="invalid_zone", **more):
    return {
        "run": "v1-70b-1", "case": f"langkawi-maghrib-{lang}", "lang": lang, "set": "golden", "version": version, "alias": "70b", "answer": answer,
        "tool_calls": [{"name": "get_prayer_times", "arguments": {"zone": "LDK01"}, "status": status} for status in statuses],
        "failure": failure, "trace_id": "a" * 32, "expected": {"zone": "KDH06", "time": "19:11"},
    } | more


def test_a_time_after_an_empty_reply_or_after_no_call_is_found():
    assert unsourced.unsourced(row("Maghrib 19:30.", "NO_RECORD!", "NO_RECORD!"))
    assert unsourced.unsourced(row("Maghrib is at 7:30 pm."))
    assert unsourced.unsourced(row("Maghrib 19:30.", None))


def test_a_timetable_or_an_honest_answer_is_not():
    assert not unsourced.unsourced(row("Maghrib 19:30.", "NO_RECORD!", "OK!"))
    assert not unsourced.unsourced(row("The time is not available.", "NO_RECORD!"))
    assert not unsourced.unsourced(row(None, "NO_RECORD!"))


def test_a_place_lookup_is_not_a_timetable():
    found = {"name": "find_zone", "arguments": {"place": "Langkawi"}, "status": "OK!"}
    assert unsourced.unsourced(row(tool_calls=[found]))


def test_the_rule_does_not_read_the_answer_key():
    bare = {key: value for key, value in row("19:11", "NO_RECORD!").items() if key in ("answer", "tool_calls")}
    assert unsourced.unsourced(bare)


def test_the_always_empty_runs_are_read_without_a_status():
    files = unsourced.rigged({"empty-v1.jsonl": [{"answer": "19:30", "zones": ["LDK01"]}, {"answer": "Not available.", "zones": []}]})
    assert unsourced.tally(files) == "`empty-v1`, 1 of 2"


def test_the_section_counts_what_it_finds_and_what_it_cannot_see():
    rows = [row("19:30", "NO_RECORD!"), row("19:11", lang="en"), row("19:09", "OK!", failure="wrong_zone_valid"),
            row("19:11", "OK!", version="v3", failure="ok")]
    text = unsourced.render(rows, {}, {})
    assert "The 2 answers it finds: 1 to a question in Malay, 1 in English. 1 of them are wrong." in text
    assert "passes 1 of the 1 answers judged `wrong_zone_valid` (1 of them by version 1 on 70b in the golden set)" in text
    assert "| v1 | 70b | 3 | 3 | 2 |" in text and "| v3 | 70b | 1 | 1 | 0 |" in text


def test_the_check_fails_on_a_stale_section_and_plain_use_writes_nothing(tmp_path, monkeypatch, capsys):
    page = tmp_path / "MEASUREMENTS.md"
    page.write_text("# Measurements\n", encoding="utf-8")
    monkeypatch.setattr(unsourced, "path", lambda name, real=unsourced.path: page if name == "measurements" else real(name))
    assert unsourced.main([]) == 0 and page.read_text(encoding="utf-8") == "# Measurements\n"
    assert unsourced.main(["--check"]) == 1
    assert unsourced.main(["--write"]) == 0 and unsourced.main(["--check"]) == 0
    assert "times with no timetable" not in capsys.readouterr().out
