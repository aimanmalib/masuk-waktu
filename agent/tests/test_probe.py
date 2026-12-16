"""The H0 probe, offline: what a row keeps, when it stops, and that docs/MEASUREMENTS.md is what the report writes."""

import json
import sys
from pathlib import Path

import httpx
import pytest

from masuk_waktu.budget import Budget, BudgetExceeded, QuotaReached
from masuk_waktu.jakim import JakimClient
from masuk_waktu.jakim_cache import Cache

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import probe_direct  # noqa: E402
import probe_report  # noqa: E402

FIXTURES = Path(__file__).parent / "fixtures" / "jakim"
SPEC = json.loads(probe_direct.SPEC.read_text(encoding="utf-8"))
CASE = {
    "id": "jb", "question": "Maghrib in Johor Bahru?", "expected_zone": "JHR02", "prayer": "maghrib",
}


def prober(tmp_path, reply, status=200):
    def jakim(request):
        name = "today_JHR02" if request.url.params["zone"] == "JHR02" else "no_record_XXX99"
        return httpx.Response(200, text=(FIXTURES / f"{name}.json").read_text(encoding="utf-8"))

    http = httpx.Client(base_url="https://models.invalid/v1",
                        transport=httpx.MockTransport(lambda request: httpx.Response(status, json=reply)))
    client = JakimClient(Cache(tmp_path / "cache.sqlite"), httpx.MockTransport(jakim), sleep=lambda _: None)
    return probe_direct.Prober(http, Budget("eval", tmp_path / "ledger.sqlite"), client, SPEC)


def reply(arguments):
    call = {"type": "function", "function": {"name": "get_prayer_times", "arguments": arguments}}
    return {"usage": {"prompt_tokens": 100, "completion_tokens": 10},
            "choices": [{"message": {"content": None, "tool_calls": [call]}}]}


def test_a_made_up_zone_is_kept_next_to_the_right_one_and_counted(tmp_path):
    probe = prober(tmp_path, reply('{"zone": "JB01", "period": "today"}'))
    row = probe.tool("70b", CASE)
    assert (row["zone"], row["jakim"]["chosen"]["status"]) == ("JB01", "NO_RECORD!")
    assert row["jakim"]["expected"]["time"]
    assert probe.budget.spent() == pytest.approx(row["neurons"], abs=0.001) and row["neurons"] > 0


def test_unreadable_arguments_are_an_error_not_a_zone(tmp_path):
    row = prober(tmp_path, reply("{not json")).tool("70b", CASE)
    assert "zone" not in row and row["error"] == "unreadable tool arguments"


def test_a_failed_request_is_a_row_and_a_quota_answer_stops_the_run(tmp_path):
    assert prober(tmp_path, {}, status=500).plain("8b")["error"] == "HTTP 500"
    busy = {"errors": [{"code": 3040, "message": "Capacity temporarily exceeded, please try again."}]}
    assert prober(tmp_path, busy, status=429).plain("8b")["error"] == "HTTP 429"
    used_up = {"errors": [{"code": 3036, "message": "You have used up your daily free allocation of 10,000 neurons."}]}
    with pytest.raises(QuotaReached):
        prober(tmp_path, used_up, status=429).plain("8b")


def test_no_request_is_sent_once_the_cap_is_reached(tmp_path):
    probe = prober(tmp_path, reply("{}"))
    probe.budget.record("70b", 10**9, 0)
    with pytest.raises(BudgetExceeded):
        probe.plain("8b")


def test_verdicts():
    assert [probe_report.verdict(code, "JHR02") for code in ("JHR02", "JHR01", "JB01")] == [
        "right", "wrong place", "no such zone"]


def test_measurements_match_the_saved_runs():
    text = probe_report.MEASUREMENTS.read_text(encoding="utf-8")
    assert probe_report.replaced(text, probe_report.render()) == text


def test_the_report_leaves_other_sections_alone():
    text = f"before\n{probe_report.BEGIN}\nold\n{probe_report.END}\nafter\n"
    assert probe_report.replaced(text, "new") == "before\nnew\nafter\n"
