"""The runner and the scorer offline: scripted models, recorded JAKIM answers, an in-memory Sentry."""

import asyncio
import json
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx
import pytest
from pydantic_ai.messages import ModelResponse, TextPart, ToolCallPart
from pydantic_ai.models.function import FunctionModel

from masuk_waktu.budget import Budget, BudgetExceeded
from masuk_waktu.jakim import JakimClient
from masuk_waktu.jakim_cache import Cache
from masuk_waktu.tools import TOOLS

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from eval import run as runner  # noqa: E402
from eval import score  # noqa: E402
from eval.settings import settings  # noqa: E402

from conftest import FIXTURES, Outbox  # noqa: E402

NOW = datetime(2026, 12, 16, 10, 0, tzinfo=ZoneInfo("Asia/Kuala_Lumpur")).timestamp()
WEEK = json.loads((FIXTURES / "week_JHR02.json").read_text(encoding="utf-8"))["prayerTime"]
MAGHRIB = [row["maghrib"][:5] for row in WEEK]  # today, tomorrow, ...
FAJR = [row["fajr"][:5] for row in WEEK]  # differs between today and tomorrow in the recording
assert FAJR[0] != FAJR[1], "the wrong-date test needs a time that moves overnight"
CASES = [
    {"id": "jb-maghrib-en", "lang": "en", "question": "What time is Maghrib in Johor Bahru today?", "place": "Johor Bahru",
     "prayer": "maghrib", "day_offset": 0, "expected_zone": "JHR02"},
    {"id": "jb-fajr-tomorrow", "lang": "ms", "question": "Pukul berapa Subuh di Johor Bahru esok?",
     "place": "Johor Bahru", "prayer": "fajr", "day_offset": 1, "expected_zone": "JHR02"},
    {"id": "jb-isha-en", "lang": "en", "question": "When is Isha in Johor Bahru today?", "place": "Johor Bahru",
     "prayer": "isha", "day_offset": 0, "expected_zone": "JHR02"},
]
ITEM = {"version": "v1", "alias": "70b", "set": "golden", "repeat": 1}


def jakim_client(tmp_path, down=False):
    def reply(request):
        if down:
            return httpx.Response(503)
        zone, period = request.url.params["zone"], request.url.params["period"]
        name = f"{period}_JHR02" if zone == "JHR02" else "no_record_XXX99"
        return httpx.Response(200, text=(FIXTURES / f"{name}.json").read_text(encoding="utf-8"))

    return JakimClient(Cache(tmp_path / "cache.sqlite"), httpx.MockTransport(reply), clock=lambda: NOW,
                       sleep=lambda _: None)


def model(answer):
    """Calls JHR02 for today, then answers with `answer`."""

    def reply(messages, info):
        if len(messages) == 1:
            return ModelResponse([ToolCallPart("get_prayer_times", {"zone": "JHR02", "period": "today"})])
        return ModelResponse([TextPart(answer)])

    return FunctionModel(reply, model_name="scripted")


@pytest.fixture
def setup(tmp_path, monkeypatch):
    monkeypatch.setattr(runner, "cases", lambda name: CASES)
    monkeypatch.setattr(score, "golden_size", lambda name: len(CASES))
    box = Outbox()

    def make(answer=f"Subuh {FAJR[0]}, Maghrib {MAGHRIB[0]}.", budget=None, down=False):
        return runner.Evaluator(
            tmp_path / "raw", budget or Budget("eval", tmp_path / "ledger.sqlite", clock=lambda: NOW),
            jakim_client(tmp_path, down), lambda alias: model(answer),
            {"dsn": "https://public@example.invalid/1", "transport": box}, clock=lambda: NOW,
        )

    make.box, make.raw = box, tmp_path / "raw"
    yield make
    import sentry_sdk
    sentry_sdk.init()


def rows(raw):
    return [json.loads(line) for file in sorted(raw.glob("*.jsonl")) for line in file.read_text().splitlines()]


def test_a_run_writes_one_judged_row_per_case_with_what_the_prd_asks(setup):
    assert asyncio.run(setup().queue([ITEM])) == runner.DONE
    written = rows(setup.raw)
    assert [(row["case"], row["failure"]) for row in written] == [
        ("jb-maghrib-en", "ok"), ("jb-fajr-tomorrow", "wrong_date"), ("jb-isha-en", "wrong_prayer")]
    first = written[0]
    assert set(first) == score.ROW_KEYS
    assert first["run"] == "v1-70b-202612160200" and (setup.raw / f"{first['run']}.jsonl").exists()
    assert first["expected"] == {"expect": "answer", "zone": "JHR02", "prayer": "maghrib", "date": "2026-12-16",
                                 "time": MAGHRIB[0]}
    assert first["tool_calls"][0]["name"] == "get_prayer_times" and first["tool_calls"][0]["bytes"] > 0
    assert first["input_tokens"] > 0 and first["neurons"] > 0 and first["model_calls"] == 2
    assert written[1]["expected"]["date"] == "2026-12-17" and written[1]["expected"]["time"] == FAJR[1]


def test_the_verdict_and_case_reach_sentry_on_the_question_span(setup):
    asyncio.run(setup().queue([ITEM]))
    spans = [span for span in setup.box.spans() if span["name"] == "answer_question v1"]
    verdicts = {span["attributes"]["eval.case"]: span["attributes"]["eval.failure"] for span in spans}
    assert verdicts == {"jb-maghrib-en": "ok", "jb-fajr-tomorrow": "wrong_date", "jb-isha-en": "wrong_prayer"}
    assert {span["attributes"]["sentry.environment"] for span in spans} == {"eval"}
    trace_ids = {row["trace_id"] for row in rows(setup.raw)}
    assert trace_ids == {span["trace_id"] for span in spans} and len(trace_ids) == 3


class Allowance(Budget):
    """A ledger that lets `requests` model requests through and then says the day is used up."""

    def __init__(self, path, requests):
        super().__init__("eval", path, clock=lambda: NOW)
        self.left = requests

    def check(self, expected=0):
        self.left -= 1
        if self.left < 0:
            raise BudgetExceeded("eval: used up for today")


def test_sentry_starts_before_the_agent_is_built(setup, monkeypatch):
    """The Pydantic AI integration adds its span hooks in Agent.__init__: an agent built before the first init
    sends no invoke_agent or execute_tool spans, which is what the first run of each day lost."""
    order = []
    init, agent = runner.observability.init, runner.PrayerAgent
    monkeypatch.setattr(runner.observability, "init", lambda *a, **k: (order.append("init"), init(*a, **k))[1])
    monkeypatch.setattr(runner, "PrayerAgent", lambda *a, **k: (order.append("agent"), agent(*a, **k))[1])
    asyncio.run(setup().queue([ITEM]))
    assert order[:2] == ["init", "agent"]


def test_a_used_up_day_pauses_and_the_next_start_carries_on_without_asking_again(setup, tmp_path):
    assert asyncio.run(setup(budget=Allowance(tmp_path / "a.sqlite", 3)).queue([ITEM])) == runner.PAUSED
    assert [row["case"] for row in rows(setup.raw)] == ["jb-maghrib-en"]
    assert json.loads((setup.raw / "state.json").read_text())["items"]["v1-70b-golden-r1"]["status"] == runner.PAUSED

    assert asyncio.run(setup(budget=Allowance(tmp_path / "b.sqlite", 99)).queue([ITEM])) == runner.DONE
    assert [row["case"] for row in rows(setup.raw)] == [case["id"] for case in CASES]
    assert len(list(setup.raw.glob("*.jsonl"))) == 1


def test_jakim_down_pauses_before_any_neuron_is_spent(setup, tmp_path):
    budget = Budget("eval", tmp_path / "ledger.sqlite", clock=lambda: NOW)
    assert asyncio.run(setup(budget=budget, down=True).queue([ITEM])) == runner.PAUSED
    assert rows(setup.raw) == [] and budget.spent() == 0


def test_an_agent_failure_is_scored_as_error_and_the_run_goes_on(setup, monkeypatch):
    monkeypatch.setitem(runner.settings()["cut_rule"], "sample", 99)
    evaluator = setup()
    evaluator.model_for = lambda alias: FunctionModel(
        lambda messages, info: ModelResponse([ToolCallPart("get_prayer_times", {"zone": "JHR02", "period": "today"})]))
    assert asyncio.run(evaluator.queue([ITEM])) == runner.DONE
    written = rows(setup.raw)
    assert {row["failure"] for row in written} == {"error"}
    assert written[0]["error"].startswith("ToolBudgetExceeded")


def test_a_version_not_built_yet_is_passed_over(setup, monkeypatch):
    monkeypatch.delitem(TOOLS, "v3")
    later = {"version": "v3", "alias": "70b", "set": "golden", "repeat": 1}
    assert asyncio.run(setup().queue([later, ITEM])) == runner.DONE
    state = json.loads((setup.raw / "state.json").read_text())
    assert list(state["items"]) == ["v1-70b-golden-r1"]


@pytest.mark.parametrize("days, cut", [(0, True), (1000, False)])
def test_the_cut_rule_is_worked_out_once_and_drops_the_marked_repeat(setup, monkeypatch, days, cut):
    monkeypatch.setitem(runner.settings()["cut_rule"], "sample", 2)
    monkeypatch.setitem(runner.settings()["cut_rule"], "days", days)
    queue = [ITEM, ITEM | {"repeat": 2}, ITEM | {"repeat": 3, "drop_if_cut": True}]
    assert asyncio.run(setup().queue(queue)) == runner.DONE
    state = json.loads((setup.raw / "state.json").read_text())
    assert state["cut"]["cut"] is cut and state["cut"]["sample"] == 2
    assert state["cut"]["cases_left"] == len(CASES) * 3 - 2
    assert state["cut"]["repeats"] == (2 if cut else 3)
    assert (state["items"]["v1-70b-golden-r3"]["status"] == runner.DROPPED) is cut
    assert len(list(setup.raw.glob("*.jsonl"))) == (2 if cut else 3)


def test_promote_copies_finished_runs_only_and_never_rewrites(setup, tmp_path):
    evaluator = setup()
    asyncio.run(evaluator.queue([ITEM]))
    evaluator.state["items"]["v1-8b-golden-r1"] = {"file": "v1-8b-202612160300", "status": runner.PAUSED}
    evaluator.save()
    results = tmp_path / "results"
    copied = runner.promote(setup.raw, results)
    assert [file.name for file in copied] == ["v1-70b-202612160200.jsonl"]
    assert runner.promote(setup.raw, results) == []
    (results / copied[0].name).write_text("{}\n")
    with pytest.raises(SystemExit):
        runner.promote(setup.raw, results)


def test_the_scorer_reports_each_run_and_rejects_bad_rows(setup, tmp_path):
    asyncio.run(setup().queue([ITEM]))
    runs = score.load(setup.raw)
    assert score.problems(runs) == []
    text = score.render(runs, None)
    assert "| `v1-70b-202612160200` | v1 | 70b | 1 | 1/3 (33.3 %) | wrong_prayer 1, wrong_date 1 |" in text
    name, written = next(iter(runs.items()))
    bad = {name: [written[0] | {"correct": False}, written[0]], "v1-70b.jsonl": written}
    found = score.problems(bad)
    assert any("correct and failure disagree" in line for line in found)
    assert any("appears 2 times" in line for line in found)
    assert any("name is not" in line for line in found)
    minor = {"v3.2-70b-202612250200.jsonl": [row | {"version": "v3.2", "run": "v3.2-70b-202612250200"} for row in written]}
    assert score.problems(minor) == []


def test_the_committed_measurements_match_the_committed_results():
    assert score.main(["--check"]) == 0


def test_the_queue_follows_the_prd_order_and_names_known_models():
    items = json.loads((ROOT / settings()["queue"]).read_text())["items"]
    from masuk_waktu.settings import config
    assert {item["alias"] for item in items} <= set(config("models")["models"])
    assert items[0] == ITEM and sum(item.get("drop_if_cut", False) for item in items) == 1
    assert len({runner.key(item) for item in items}) == len(items)
