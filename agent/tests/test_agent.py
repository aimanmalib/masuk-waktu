"""Version 1 offline: what the model is told, what the tool returns, when a run stops, and what Sentry receives."""

import asyncio
import json

import pytest
from pydantic_ai.messages import ModelResponse, TextPart, ToolCallPart
from pydantic_ai.models.function import FunctionModel

from masuk_waktu.agent import PrayerAgent
from masuk_waktu.budget import BudgetExceeded
from masuk_waktu.observability import release, traced_run
from masuk_waktu.run import Run, ToolBudgetExceeded
from masuk_waktu.settings import config, prompt
from masuk_waktu.tools import TOOLS
from masuk_waktu.zones import zones

QUESTION = "What time is Maghrib in Johor Bahru today?"


def calls(zone, period="today", times=1):
    return ModelResponse([ToolCallPart("get_prayer_times", {"zone": zone, "period": period}) for _ in range(times)])


def script(*responses):
    """A model that gives these responses in order, and repeats the last one."""
    seen = []

    def reply(messages, info):
        seen.append((messages, info))
        return responses[min(len(seen), len(responses)) - 1]

    model = FunctionModel(reply, model_name="scripted")
    model.seen = seen
    return model


def agent(model, budget, jakim):
    return PrayerAgent("v1", budget, jakim=jakim, model=model)


def ask(agent, run=None, tags=None, verdict=None):
    async def go():
        with traced_run(agent.version, agent.alias, tags) as trace:
            result = await agent.ask(QUESTION, run)
            if verdict:
                trace.score(*verdict)
            return result, trace.id

    return asyncio.run(go())


def by_op(outbox):
    found = {}
    for span in outbox.spans():
        found.setdefault(span["attributes"].get("sentry.op"), []).append(span)
    return found


def test_the_model_gets_the_prompt_the_date_and_jakims_whole_answer(budget, jakim):
    model = script(calls("jhr02"), ModelResponse([TextPart("Maghrib: see JAKIM.")]))
    run, _ = ask(agent(model, budget, jakim))
    told = model.seen[0][0][0].instructions
    assert f"{jakim.now():%B %Y}" in told and "{today}" not in told
    returned = model.seen[1][0][-1].parts[0].content
    assert returned == jakim.fetch("JHR02").raw and "bearing" in returned
    assert (run.zone, run.tool_calls[0].status, run.answer) == ("JHR02", "OK!", "Maghrib: see JAKIM.")
    assert run.tool_calls[0].payload_bytes == len(json.dumps(returned, ensure_ascii=False, separators=(",", ":")).encode())


def test_v1_is_told_codes_exist_but_not_which_ones():
    named = [code for code in zones() if code in prompt("v1.md")]
    assert named == ["SGR01"]


def test_the_tool_offers_the_periods_jakim_has():
    schema = TOOLS["v1"][0].function_schema.json_schema
    assert schema["properties"]["period"]["enum"] == config("jakim")["periods"]


def test_no_record_reaches_the_model_as_a_success_and_leaves_no_card(outbox, budget, jakim):
    model = script(calls("JB01"), ModelResponse([TextPart("Sorry.")]))
    run, _ = ask(agent(model, budget, jakim))
    assert model.seen[1][0][-1].parts[0].content["status"] == "NO_RECORD!"
    assert (run.zone, run.day) == (None, None)
    assert outbox.events() == []
    [tool] = by_op(outbox)["gen_ai.execute_tool"]
    assert tool["status"] == "ok"
    assert tool["attributes"]["jakim.status"] == "NO_RECORD!" and tool["attributes"]["zone.official"] is False


def test_several_days_leave_no_single_row_for_the_card(budget, jakim):
    run, _ = ask(agent(script(calls("JHR02", "week"), ModelResponse([TextPart("ok")])), budget, jakim))
    assert run.zone == "JHR02" and run.day is None


def test_sentry_gets_every_span_with_the_tags_and_the_verdict(outbox, budget, jakim):
    tags = {"eval.case": "jb-maghrib-en", "eval.lang": "en", "expected.zone": "JHR02"}
    model = script(calls("JHR02"), ModelResponse([TextPart("ok")]))
    run, trace_id = ask(agent(model, budget, jakim), tags=tags, verdict=(False, "wrong_zone_valid"))
    spans = by_op(outbox)
    assert {op: len(found) for op, found in spans.items() if op and op.startswith("gen_ai")} == {
        "gen_ai.invoke_agent": 1, "gen_ai.chat": 2, "gen_ai.execute_tool": 1}
    for span in sum(spans.values(), []):
        assert span["trace_id"] == trace_id
        assert span["attributes"]["sentry.release"] == release("v1")
        assert tags.items() | {("agent.version", "v1"), ("model.alias", "70b")} <= span["attributes"].items()
    [tool] = spans["gen_ai.execute_tool"]
    expected = {"zone.code": "JHR02", "zone.official": True, "zone.resolved_by": "model", "jakim.status": "OK!",
                "jakim.payload_bytes": run.tool_calls[0].payload_bytes}
    assert expected.items() <= tool["attributes"].items()
    recorded = tool["attributes"]["gen_ai.tool.call.result"]
    assert "bearing" in recorded and "&#" not in recorded
    chats = [span["attributes"] for span in spans["gen_ai.chat"]]
    assert sum(chat["gen_ai.usage.input_tokens"] for chat in chats) == run.input_tokens > 0
    assert QUESTION in chats[0]["gen_ai.request.messages"]
    [root] = [span for span in outbox.spans() if span["name"] == "answer_question v1"]
    assert root["attributes"]["eval.correct"] is False
    assert root["attributes"]["eval.failure"] == "wrong_zone_valid"
    assert root["attributes"]["run.input_tokens"] == run.input_tokens


def test_runs_do_not_share_a_trace_or_tags(outbox, budget, jakim):
    one = agent(script(ModelResponse([TextPart("ok")])), budget, jakim)
    _, first = ask(one, tags={"eval.case": "first"})
    _, second = ask(one)
    assert first != second
    assert not any("eval.case" in span["attributes"] for span in outbox.spans() if span["trace_id"] == second)


@pytest.mark.parametrize("at_once", [1, 3])
def test_a_loop_is_stopped_and_is_one_tagged_issue(outbox, budget, jakim, at_once):
    run, limit = Run(), config("agent")["max_tool_calls"]
    with pytest.raises(ToolBudgetExceeded):
        ask(agent(script(calls("JHR02", times=at_once)), budget, jakim), run, {"eval.case": "loop"})
    assert len(run.tool_calls) > limit and sum(call.status == "OK!" for call in run.tool_calls) == limit
    assert run.model_calls > 0 and run.neurons > 0
    [event] = outbox.events()
    assert event["fingerprint"] == ["ToolBudgetExceeded"]
    assert {"agent.version": "v1", "eval.case": "loop"}.items() <= event["tags"].items()


def test_no_model_is_called_once_the_cap_is_reached(budget, jakim):
    budget.record("70b", 10**9, 0)
    model = script(ModelResponse([TextPart("ok")]))
    with pytest.raises(BudgetExceeded):
        ask(agent(model, budget, jakim))
    assert model.seen == []


def test_an_answer_too_large_for_what_is_left_is_not_sent_back(budget, jakim):
    """The second request carries a month of rows; with only a little left it is refused before it is sent."""
    one = agent(script(calls("JHR02", "month"), ModelResponse([TextPart("ok")])), budget, jakim)
    # leave room for the first request only
    room = 150
    rate = config("models")["models"]["70b"]["neurons_per_m_input"]
    budget.record("70b", round((budget.cap - room) * 1_000_000 / rate), 0)
    with pytest.raises(BudgetExceeded):
        ask(one)
    assert len(one.model.seen) == 1 and budget.spent() < budget.cap


def test_a_version_that_is_not_built_says_so(budget, jakim):
    with pytest.raises(ValueError, match="v9"):
        PrayerAgent("v9", budget, jakim=jakim, model=script())
