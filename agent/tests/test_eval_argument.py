"""eval/argument.py and eval/sentry_cost.py: small invented rows in, the counted section out."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from eval import argument, sentry_cost  # noqa: E402


def row(lang="ms", answer="Maghrib 19:30.", zone="LDK01", status="NO_RECORD!", failure="invalid_zone", alias="70b", **more):
    return {
        "run": "v1-70b-1", "case": f"langkawi-maghrib-{lang}", "lang": lang, "alias": alias, "answer": answer, "error": None,
        "tool_calls": [{"name": "get_prayer_times", "arguments": {"zone": zone}, "status": status}],
        "failure": failure, "input_tokens": 800, "output_tokens": 40, "latency_ms": 3000, "trace_id": "0" * 32, "expected": {"zone": "KDH06", "time": "19:11"},
    } | more


def test_an_empty_result_is_told_apart_by_what_was_written():
    rows = [row(), row("en", "It is not available."), row("en", None, error="ToolBudgetExceeded: …"), row(status="OK!")]
    assert [argument.empty_handed(r) for r in rows] == [True, True, True, False]
    assert [argument.outcome(r) for r in rows[:3]] == ["made up", "said so", "error"]
    assert argument.by_language(rows) == [["70b", "en", 2, 1, 2, 1, 1, 0, "–"], ["70b", "ms", 1, 1, 1, 0, 0, 1, "19–19"]]


def test_a_refused_last_call_does_not_hide_the_empty_ones():
    tired = row(answer=None, error="ToolBudgetExceeded: …")
    tired["tool_calls"].append({"name": "get_prayer_times", "arguments": {"zone": "LDK02"}, "status": None})
    assert argument.empty_handed(tired) and argument.outcome(tired) == "error"


def test_a_right_minute_from_the_wrong_zone_is_counted_as_luck():
    text = argument.wrong_place([row(answer="19:11", zone="KDH01", status="OK!", failure="wrong_zone_valid"),
                                 row(answer="19:09", zone="KDH02", status="OK!", failure="wrong_zone_valid")])
    assert "place: 2 answers" in text and "1 of those codes end in `01`" in text and "In 1 of them" in text


def test_only_a_pair_from_one_run_is_shown_side_by_side():
    both = argument.pairs([row(), row("en", "Not available.")])
    assert len(both) == 1 and "LDK01 → no time" in both[0][2] and "LDK01 → 19:30" in both[0][3]
    assert argument.pairs([row(), row("en", "Not available.", run="v1-70b-2")]) == []


def test_cost_names_the_model_sentry_has_no_price_for():
    text = sentry_cost.render({"window": sentry_cost.WINDOW, "models": {
        "70b": {"calls": 1000, "tokens_in": 1_000_000, "tokens_out": 0, "sentry_usd": 0.293348},
        "8b": {"calls": 7, "tokens_in": 100, "tokens_out": 10, "sentry_usd": None}}})
    assert "Over 1,000 calls on 1 models the two totals are 0.0 % apart" in text
    assert "8b: 7 of 7 calls show tokens and no cost" in text


def test_the_cost_of_an_invented_answer_is_set_beside_the_honest_one():
    text = argument.medians([row(), row("en", "Not available.", input_tokens=2000), row("en", "Not available.", input_tokens=2200)])
    assert "en, said so: 2,140 tokens, 3.0 s (2 runs)" in text and "ms, made up: 840 tokens, 3.0 s (1 runs)" in text


def test_what_sentry_holds_for_these_runs_is_stated_with_what_is_missing():
    text = argument.in_sentry({"runs": 3, "traces": 3, "with_tool_span": 2, "spans_by_status": {"ok": 1444}})
    assert "3 of the 3 runs" in text and "1,444 spans in all: 1,444 with status `ok`" in text and "2 of the traces have a tool span" in text
