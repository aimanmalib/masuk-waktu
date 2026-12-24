"""Versions 2 and 3 offline: the zone table, the place lookup first, one day back, and every way version 3 stops."""

import asyncio
from datetime import datetime

import httpx
import pytest
from pydantic_ai.messages import ModelResponse, RetryPromptPart, TextPart, ToolCallPart, ToolReturnPart, UserPromptPart
from pydantic_ai.models.function import FunctionModel
from pydantic_core import to_json

from conftest import FIXTURES
from masuk_waktu.agent import PrayerAgent, instructions
from masuk_waktu.grounding import GroundingFailed, clock_times, readings, ungrounded
from masuk_waktu.jakim import JakimClient, JakimNoRecord, local_tz
from masuk_waktu.jakim_cache import Cache
from masuk_waktu.observability import traced_run
from masuk_waktu.run import Run, ToolBudgetExceeded
from masuk_waktu.settings import config
from masuk_waktu.tools import day_reply
from masuk_waktu.zones import zones

NOW = datetime(2026, 12, 16, 12, 0, tzinfo=local_tz())  # the day the JAKIM fixtures were recorded
QUESTION = "What time is Maghrib in Johor Bahru today?"


@pytest.fixture
def jakim(tmp_path):
    """The recorded JHR02 answers on the day they were recorded; every other zone has no record."""
    requests = []

    def reply(request):
        zone, period = request.url.params["zone"], request.url.params["period"]
        requests.append(period)
        name = f"{period}_JHR02" if zone == "JHR02" else "no_record_XXX99"
        return httpx.Response(200, text=(FIXTURES / f"{name}.json").read_text(encoding="utf-8"))

    client = JakimClient(Cache(tmp_path / "cache.sqlite"), httpx.MockTransport(reply), NOW.timestamp, lambda _: None)
    client.requests = requests
    return client


def tool(name, **arguments):
    return ModelResponse([ToolCallPart(name, arguments)])


def text(words):
    return ModelResponse([TextPart(words)])


def script(*responses):
    """A model that gives these responses in order, and repeats the last one."""
    seen = []

    def reply(messages, info):
        seen.append(messages)
        return responses[min(len(seen), len(responses)) - 1]

    model = FunctionModel(reply, model_name="scripted")
    model.seen = seen
    return model


def ask(model, budget, jakim, run=None, version="v3"):
    async def go():
        with traced_run(version, "70b", {"eval.case": "v3-test"}):
            return await PrayerAgent(version, budget, jakim=jakim, model=model).ask(QUESTION, run)

    return asyncio.run(go())


def returned(model, call):
    """What the model was handed back after its `call`-th request."""
    kinds = (ToolReturnPart, RetryPromptPart, UserPromptPart)
    return [part for part in model.seen[call][-1].parts if isinstance(part, kinds)]


def retried(part):
    """A tool's ModelRetry comes back as a return marked "retried"; an output validator's as automated feedback."""
    feedback = isinstance(part, UserPromptPart) and "retry_feedback" in str(part.content)
    return feedback or isinstance(part, RetryPromptPart) or getattr(part, "outcome", None) == "retried"


def maghrib(jakim, period="today", index=0):
    return f"{jakim.fetch('JHR02', period).days[index].times['maghrib']:%H:%M}"


def happy(jakim, day="2026-12-16", index=0, period="today"):
    return script(
        tool("find_zone", place="Johor Bahru"),
        tool("get_prayer_times", zone="JHR02", date=day),
        text(f"Maghrib in Johor Bahru is at {maghrib(jakim, period, index)}."),
    )


def test_v2_is_told_every_zone_from_the_data_file():
    told = instructions("v2", NOW)
    assert all(f"{code} | {zone['state']} | {zone['text']}" in told for code, zone in zones().items())
    assert "{" not in told


def test_v3_is_told_the_date_and_the_prayer_keys():
    told = instructions("v3", NOW)
    assert "2026-12-16" in told and "maghrib (Maghrib / Maghrib)" in told and "fajr (Subuh / Fajr)" in told
    assert "{" not in told


def test_v2_uses_the_same_tool_as_v1(budget, jakim):
    run = ask(script(tool("get_prayer_times", zone="JHR02", period="today"), text("ok")), budget, jakim, version="v2")
    assert (run.zone, run.tool_calls[0].status) == ("JHR02", "OK!")


def test_v3_finds_the_zone_then_reads_one_day(outbox, budget, jakim):
    model = happy(jakim)
    run = ask(model, budget, jakim)
    [found] = returned(model, 1)
    assert found.content["code"] == "JHR02" and found.content["status"] == "found"
    [row] = returned(model, 2)
    assert row.content["date"] == "2026-12-16" and row.content["times"]["maghrib"] == maghrib(jakim)
    assert [call.name for call in run.tool_calls] == ["find_zone", "get_prayer_times"]
    assert run.tool_calls[1].arguments == {"zone": "JHR02", "date": "2026-12-16"}
    assert (run.zone, run.day.day.isoformat(), run.tool_calls[1].status) == ("JHR02", "2026-12-16", "OK!")
    assert run.tool_calls[1].payload_bytes == len(to_json(row.content)) <= config("agent")["v3_payload_max_bytes"]
    assert outbox.events() == []
    tools = [span["attributes"] for span in outbox.spans() if span["attributes"].get("sentry.op") == "gen_ai.execute_tool"]
    assert {"zone.status": "found", "zone.code": "JHR02", "zone.match": "exact"}.items() <= tools[0].items()
    assert {"zone.resolved_by": "find_zone", "jakim.status": "OK!"}.items() <= tools[1].items()


@pytest.mark.parametrize("day, index, period", [("2026-12-17", 16, "month"), ("2026-12-30", 29, "month")])
def test_a_later_day_this_month_comes_from_the_month(budget, jakim, day, index, period):
    run = ask(happy(jakim, day, index, period), budget, jakim)
    assert run.day.day.isoformat() == day and run.answer.endswith(f"{maghrib(jakim, period, index)}.")
    assert "week" not in jakim.requests


def test_every_day_fits_the_payload_limit_for_every_zone(jakim):
    limit = config("agent")["v3_payload_max_bytes"]
    rows = jakim.fetch("JHR02", "month").days
    assert max(len(to_json(day_reply(code, row))) for code in zones() for row in rows) <= limit


@pytest.mark.parametrize("calls, hint", [
    ([tool("get_prayer_times", zone="JB01", date="2026-12-16")], "not a JAKIM zone code"),
    ([tool("get_prayer_times", zone="JHR01", date="2026-12-16")], "Call find_zone for the place first"),
    ([tool("find_zone", place="Johor Bahru"), tool("get_prayer_times", zone="JHR02", date="2027-03-01")], "up to 31 days"),
])
def test_a_bad_call_goes_back_to_the_model_without_reaching_jakim(budget, jakim, calls, hint):
    model = script(*calls, text("Sorry."))
    run = ask(model, budget, jakim)
    [retry] = returned(model, len(calls))
    assert retried(retry) and hint in str(retry.content)
    assert run.tool_calls[-1].status is None and run.zone is None and jakim.requests == []


def test_a_zone_found_for_another_place_cannot_be_swapped_in(budget, jakim):
    model = script(tool("find_zone", place="Shah Alam"), tool("get_prayer_times", zone="JHR02", date="2026-12-16"), text("?"))
    ask(model, budget, jakim)
    [retry] = returned(model, 2)
    assert retried(retry) and jakim.requests == []


def test_no_record_ends_the_run_as_one_tagged_issue(outbox, budget, jakim):
    model = script(tool("find_zone", place="Shah Alam"), tool("get_prayer_times", zone="SGR01", date="2026-12-16"))
    run = Run()
    with pytest.raises(JakimNoRecord):
        ask(model, budget, jakim, run)
    assert run.tool_calls[-1].arguments["zone"] == "SGR01" and run.zone is None
    [event] = outbox.events()
    assert event["fingerprint"] == ["JakimNoRecord"]
    assert {"agent.version": "v3", "eval.case": "v3-test"}.items() <= event["tags"].items()


def test_a_time_jakim_did_not_give_is_sent_back_once(budget, jakim):
    good = f"Maghrib in Johor Bahru is at {maghrib(jakim)}."
    model = script(tool("find_zone", place="Johor Bahru"), tool("get_prayer_times", zone="JHR02", date="2026-12-16"),
                   text("Maghrib in Johor Bahru is at 18:01."), text(good))
    run = ask(model, budget, jakim)
    [retry] = returned(model, 3)
    assert retried(retry) and "18:01" in str(retry.content)
    assert run.answer == good and run.model_calls == 4


def test_a_second_ungrounded_answer_is_one_tagged_issue(outbox, budget, jakim):
    run = Run()
    with pytest.raises(GroundingFailed):
        ask(script(text("Maghrib in Johor Bahru is at 19:05.")), budget, jakim, run)
    assert run.model_calls == 2 and run.tool_calls == []
    [event] = outbox.events()
    assert event["fingerprint"] == ["GroundingFailed"] and event["tags"]["agent.version"] == "v3"


def test_an_answer_with_no_time_needs_no_tool(budget, jakim):
    run = ask(script(text("Which part of Johor do you mean?")), budget, jakim)
    assert run.answer == "Which part of Johor do you mean?" and run.model_calls == 1


def test_a_v3_loop_is_stopped_and_is_one_tagged_issue(outbox, budget, jakim):
    run = Run()
    with pytest.raises(ToolBudgetExceeded):
        ask(script(tool("find_zone", place="Johor Bahru")), budget, jakim, run)
    assert len(run.tool_calls) == config("agent")["max_tool_calls"] + 1
    [event] = outbox.events()
    assert event["fingerprint"] == ["ToolBudgetExceeded"] and event["tags"]["agent.version"] == "v3"


@pytest.mark.parametrize("answer, times", [
    ("Maghrib 18:57, Isyak 20.11", [(18, 57), (20, 11)]),
    ("Subuh 05:41:00 pada 16.12.2026", [(5, 41)]),
    ("Tarikh 16-12-2026, tiada waktu", []),
])
def test_clock_times_are_read_and_dates_are_not(answer, times):
    assert clock_times(answer) == times


def test_the_12_hour_reading_of_a_jakim_time_is_grounded():
    grounded = readings([datetime(2026, 12, 16, 18, 57), datetime(2026, 12, 16, 12, 56)])
    assert ungrounded("6:57 pm, 12:56, 18:57", grounded) == []
    assert ungrounded("06:58 or 0:56", grounded) == ["06:58", "00:56"]
