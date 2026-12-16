"""The HTTP service: the card comes from JAKIM, failures have a reason, and visitor data stays out of Sentry."""

import pytest
from fastapi.testclient import TestClient
from pydantic_ai.messages import ModelResponse, TextPart, ToolCallPart
from pydantic_ai.models.function import FunctionModel

from masuk_waktu.agent import PrayerAgent
from masuk_waktu.api import create_app
from masuk_waktu.settings import config

ASK = {"question": "Maghrib di Johor Bahru?", "lang": "ms"}


def answers(messages, info):
    if len(messages) == 1:
        return ModelResponse([ToolCallPart("get_prayer_times", {"zone": "JHR02", "period": "today"})])
    return ModelResponse([TextPart("Maghrib pukul 00:00.")])


def loops(messages, info):
    return ModelResponse([ToolCallPart("get_prayer_times", {"zone": "JHR02", "period": "today"})])


@pytest.fixture
def client(outbox, budget, jakim):
    def build(model):
        return TestClient(create_app(PrayerAgent("v1", budget, jakim=jakim, model=FunctionModel(model))))

    return build


def test_the_card_is_jakims_row_whatever_the_model_wrote(client, jakim):
    body = client(answers).post("/ask", json=ASK).json()
    row = jakim.fetch("JHR02").days[0]
    assert body["answer"] == "Maghrib pukul 00:00."
    assert (body["card"]["zone"], body["card"]["date"]) == ("JHR02", row.day.isoformat())
    assert body["card"]["times"]["maghrib"] == f"{row.times['maghrib']:%H:%M}" != "00:00"
    assert body["happened"]["tool_calls"][0]["status"] == "OK!" and body["happened"]["model_calls"] == 2


def test_the_trace_id_and_conversation_are_the_ones_sentry_has(client, outbox):
    body = client(answers).post("/ask", json=ASK | {"conversation_id": "talk-0001"}).json()
    assert body["conversation_id"] == "talk-0001"
    spans = [span for span in outbox.spans() if span["trace_id"] == body["trace_id"]]
    agent_spans = [s["attributes"] for s in spans if s["attributes"].get("sentry.op", "").startswith("gen_ai")]
    assert len(agent_spans) == 4
    assert {attributes["gen_ai.conversation.id"] for attributes in agent_spans} == {"talk-0001"}


def test_visitor_data_and_health_checks_stay_out_of_sentry(client, outbox):
    http = client(answers)
    assert http.get("/healthz").json()["ok"] is True
    assert outbox.spans() == []
    http.post("/ask", json=ASK, headers={"cf-connecting-ip": "203.0.113.9", "cookie": "visitor=abc123"})
    text = outbox.text()
    assert ASK["question"] in text
    for private in ("203.0.113.9", "abc123", "testclient"):
        assert private not in text


def test_a_failed_run_has_a_reason_and_one_issue(client, outbox):
    response = client(loops).post("/ask", json=ASK)
    body = response.json()
    assert (response.status_code, body["error"]) == (502, "failed")
    assert len(body["happened"]["tool_calls"]) == config("agent")["max_tool_calls"] + 1
    [event] = outbox.events()
    assert event["contexts"]["trace"]["trace_id"] == body["trace_id"]


def test_an_empty_budget_is_503_without_a_run(client, budget):
    budget.record("70b", 10**9, 0)
    response = client(answers).post("/ask", json=ASK)
    assert (response.status_code, response.json()["error"]) == (503, "budget")


@pytest.mark.parametrize("bad", [
    {"question": ""}, {"question": "x" * (config("limits")["max_question_chars"] + 1)},
    ASK | {"conversation_id": "a b"}, ASK | {"lang": "fr"},
])
def test_bad_requests_are_refused(client, bad):
    assert client(answers).post("/ask", json=bad).status_code == 422
