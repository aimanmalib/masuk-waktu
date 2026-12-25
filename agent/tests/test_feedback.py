"""User Feedback on an answer: it reaches Sentry on that answer's trace, only for an answer this agent gave, once,
with no visitor data, through the SDK's transport (here an in-memory one)."""

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic_ai.messages import ModelResponse, TextPart, ToolCallPart
from pydantic_ai.models.function import FunctionModel

from masuk_waktu import feedback
from masuk_waktu.agent import PrayerAgent
from masuk_waktu.api import create_app
from masuk_waktu.feedback import Answered, Answers
from masuk_waktu.settings import config

ASK = {"question": "Maghrib in Johor Bahru today?", "lang": "en"}
SENT = Path(__file__).resolve().parents[2] / "tests" / "fixtures" / "feedback" / "sent.json"


def answers(messages, info):
    if len(messages) == 1:
        return ModelResponse([ToolCallPart("get_prayer_times", {"zone": "JHR02", "period": "today"})])
    return ModelResponse([TextPart("Maghrib is at 19:01.")])


def asks_back(messages, info):
    return ModelResponse([TextPart("Which town do you mean?")])


@pytest.fixture
def client(outbox, budget, jakim):
    def build(model=answers):
        return TestClient(create_app(PrayerAgent("v1", budget, jakim=jakim, model=FunctionModel(model))))

    return build


def feedbacks(outbox):
    return [body for kind, body in outbox.items if kind == "feedback"]


def test_feedback_on_an_answer_reaches_sentry_on_that_answers_trace(client, outbox):
    app = client()
    asked = app.post("/ask", json=ASK).json()
    response = app.post("/feedback", json={"trace_id": asked["trace_id"], "verdict": "wrong", "message": " Five minutes early "})
    assert response.status_code == 200
    assert set(response.json()) == set(json.loads(SENT.read_text()))
    [sent] = feedbacks(outbox)
    assert sent["event_id"] == response.json()["feedback_id"]
    assert sent["contexts"]["trace"]["trace_id"] == asked["trace_id"]
    # the span is the answer's own run, so the feedback opens on the run it is about
    runs = [s for s in outbox.spans() if s["trace_id"] == asked["trace_id"] and s["name"].startswith("answer_question")]
    assert sent["contexts"]["trace"]["span_id"] == runs[0]["span_id"]
    assert sent["contexts"]["feedback"]["message"] == config("feedback")["verdicts"]["wrong"] + " Five minutes early"
    assert sent["tags"] == {"feedback.verdict": "wrong", "agent.version": "v1", "zone": asked["card"]["zone"], "date": asked["card"]["date"]}
    assert (sent["release"], sent["environment"]) == ("masuk-waktu@1.0.0", "dev")
    assert not {"user", "request"} & set(sent) and set(sent["contexts"]["feedback"]) == {"message"}


def test_a_trace_takes_feedback_once(client, outbox):
    app = client()
    trace = app.post("/ask", json=ASK).json()["trace_id"]
    assert app.post("/feedback", json={"trace_id": trace, "verdict": "right"}).status_code == 200
    again = app.post("/feedback", json={"trace_id": trace, "verdict": "wrong"})
    assert (again.status_code, again.json()) == (404, {"error": "unknown"})
    assert len(feedbacks(outbox)) == 1


def test_only_an_answer_this_agent_gave_with_a_card_takes_feedback(client, outbox):
    app = client(asks_back)
    asked_back = app.post("/ask", json=ASK).json()
    assert asked_back["card"] is None
    for trace in (asked_back["trace_id"], "0123456789abcdef0123456789abcdef"):
        assert app.post("/feedback", json={"trace_id": trace, "verdict": "wrong"}).status_code == 404
    assert feedbacks(outbox) == []


@pytest.mark.parametrize("body", [
    {"trace_id": "ABCDEF0123456789ABCDEF0123456789", "verdict": "wrong"},
    {"trace_id": "0123456789abcdef0123456789abcde", "verdict": "wrong"},
    {"trace_id": "0123456789abcdef0123456789abcdef", "verdict": "late"},
    {"trace_id": "0123456789abcdef0123456789abcdef", "verdict": "wrong", "message": "x" * 201},
])
def test_a_malformed_feedback_is_refused(client, body):
    assert client().post("/feedback", json=body).status_code == 422


def test_switched_off_feedback_is_refused(client, outbox, monkeypatch):
    app = client()
    trace = app.post("/ask", json=ASK).json()["trace_id"]
    monkeypatch.setitem(config("feedback"), "enabled", False)
    assert app.post("/feedback", json={"trace_id": trace, "verdict": "wrong"}).json() == {"error": "off"}
    assert feedbacks(outbox) == []


def test_an_old_answer_is_forgotten_and_the_store_is_bounded(monkeypatch):
    now = [1000.0]
    store = Answers(clock=lambda: now[0])
    made = lambda n, at: Answered(f"{n:032x}", "s" * 16, "JHR02", "2026-12-25", "v1", "masuk-waktu@1.0.0", None, at)
    store.remember(made(1, now[0]))
    now[0] += config("feedback")["remember_seconds"] + 1
    assert store.take(f"{1:032x}") is None
    monkeypatch.setitem(config("feedback"), "remember_answers", 2)
    for n in (2, 3, 4):
        store.remember(made(n, now[0]))
    assert store.take(f"{2:032x}") is None and store.take(f"{4:032x}") is not None


def test_an_email_in_the_note_never_reaches_sentry():
    text = feedback.message("wrong", "write to me at someone@example.com please")
    assert "someone@example.com" not in text and config("feedback")["redact"]["with"] in text


def test_without_a_dsn_nothing_is_sent_and_the_visitor_is_told(budget, jakim):
    import sentry_sdk

    sentry_sdk.init()
    app = TestClient(create_app(PrayerAgent("v1", budget, jakim=jakim, model=FunctionModel(answers))))
    trace = app.post("/ask", json=ASK).json()["trace_id"]
    assert app.post("/feedback", json={"trace_id": trace, "verdict": "wrong"}).status_code == 503


def test_feedback_that_could_not_be_sent_can_be_sent_again(client, outbox, monkeypatch):
    app = client()
    body = {"trace_id": app.post("/ask", json=ASK).json()["trace_id"], "verdict": "wrong"}
    with monkeypatch.context() as down:
        down.setattr(feedback, "send", lambda *_: None)
        assert app.post("/feedback", json=body).status_code == 503
    assert app.post("/feedback", json=body).status_code == 200
    assert len(feedbacks(outbox)) == 1
