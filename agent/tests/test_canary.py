"""The canary's ticket on the agent's side: its spans join the evaluator's trace, in their own environment and under
their own cap, and nothing a visitor sends does that."""

import sqlite3

import pytest
from fastapi.testclient import TestClient
from pydantic_ai.messages import ModelResponse, TextPart, ToolCallPart
from pydantic_ai.models.function import FunctionModel

from masuk_waktu import observability
from masuk_waktu.agent import PrayerAgent
from masuk_waktu.api import create_app
from masuk_waktu.budget import Budget
from masuk_waktu.canary import Tickets
from masuk_waktu.settings import config

ASK = {"question": "Maghrib di Johor Bahru?", "lang": "ms"}
CANARY = config("canary")["environment"]


def answers(messages, info):
    if len(messages) == 1:
        return ModelResponse([ToolCallPart("get_prayer_times", {"zone": "JHR02", "period": "today"})])
    return ModelResponse([TextPart("Maghrib pukul 19:03.")])


def fails(messages, info):
    raise RuntimeError("the model broke")


@pytest.fixture
def client(outbox, budget, jakim):
    def build(model=answers):
        return TestClient(create_app(PrayerAgent("v1", budget, jakim=jakim, model=FunctionModel(model))))

    return build


def ticketed(budget):
    """An open canary question: its trace, and the conversation id that carries the ticket."""
    with observability.traced_run("v1", "70b", name="canary_question", op="eval.canary") as trace:
        return trace, Tickets(budget.path).issue(trace.headers())


def test_a_ticket_joins_the_trace_in_the_canary_environment_and_cap(client, outbox, budget):
    trace, conversation = ticketed(budget)
    outbox.spans()
    outbox.items.clear()
    body = client().post("/ask", json=ASK | {"conversation_id": conversation}).json()
    assert body["trace_id"] == trace.id
    spans = outbox.spans()
    [answer] = [span for span in spans if span["name"].startswith("answer_question")]
    assert (answer["trace_id"], answer["parent_span_id"]) == (trace.id, trace.span.span_id)
    joined = [span["attributes"]["sentry.op"] for span in spans if span["trace_id"] == trace.id]
    assert {"gen_ai.invoke_agent", "gen_ai.chat", "gen_ai.execute_tool"} <= set(joined)
    assert {span["attributes"]["sentry.environment"] for span in spans} == {CANARY}, "the web span too"
    assert Budget(CANARY, budget.path).spent() > 0 and budget.spent() == 0


def test_a_failed_canary_question_is_an_issue_outside_the_alerts_environment(client, outbox, budget):
    _, conversation = ticketed(budget)
    assert client(fails).post("/ask", json=ASK | {"conversation_id": conversation}).status_code == 502
    assert [event["environment"] for event in outbox.events()] == [CANARY] != [config("sentry")["setup"]["alert"]["environment"]]


def test_a_ticket_works_once_and_a_visitor_has_none(client, outbox, budget):
    http = client()
    _, conversation = ticketed(budget)
    http.post("/ask", json=ASK | {"conversation_id": conversation})
    outbox.spans()
    outbox.items.clear()
    spent = Budget(CANARY, budget.path).spent()
    for again in (conversation, "0" * 32):
        http.post("/ask", json=ASK | {"conversation_id": again})
    assert {span["attributes"]["sentry.environment"] for span in outbox.spans()} == {"dev"}
    assert Budget(CANARY, budget.path).spent() == spent and budget.spent() > 0


def test_an_old_ticket_is_refused(tmp_path):
    now = [1000.0]
    tickets = Tickets(tmp_path / "ledger.sqlite", clock=lambda: now[0])
    conversation = tickets.issue({"sentry-trace": "x"})
    now[0] += config("canary")["ticket_seconds"] + 1
    assert tickets.take(conversation) is None


def test_a_broken_tickets_file_never_costs_a_visitor_an_answer(client, budget):
    tickets = Tickets(budget.path)
    assert tickets.take("0" * 32) is None and not tickets.path.exists(), "asking does not create the file"
    tickets.path.write_bytes(b"not a database, " * 100)
    with pytest.raises(sqlite3.Error):
        tickets.issue({})
    assert client().post("/ask", json=ASK | {"conversation_id": "0" * 32}).status_code == 200


def test_the_canary_cap_stops_the_canary_only(client, budget):
    http = client()
    Budget(CANARY, budget.path).record("70b", 10**9, 0)
    _, conversation = ticketed(budget)
    assert http.post("/ask", json=ASK | {"conversation_id": conversation}).status_code == 503
    assert http.post("/ask", json=ASK).status_code == 200
