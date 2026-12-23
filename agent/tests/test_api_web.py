"""What the web page reads from `/ask`: the steps in order with their own time and tokens, and replies shaped like the
fixtures the web tests use (tests/fixtures/ask), so the page is never tested against a reply the agent cannot send."""

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic_ai.messages import ModelResponse, TextPart, ToolCallPart
from pydantic_ai.models.function import FunctionModel

from masuk_waktu.agent import PrayerAgent
from masuk_waktu.api import create_app

FIXTURES = Path(__file__).resolve().parents[2] / "tests" / "fixtures" / "ask"
ASK = {"question": "Maghrib in Johor Bahru today?", "lang": "en"}


def answers(messages, info):
    if len(messages) == 1:
        return ModelResponse([ToolCallPart("get_prayer_times", {"zone": "JHR02", "period": "today"})])
    return ModelResponse([TextPart("Maghrib is at 00:00.")])


def asks_back(messages, info):
    return ModelResponse([TextPart("Which town do you mean?")])


def loops(messages, info):
    return ModelResponse([ToolCallPart("get_prayer_times", {"zone": "JHR02", "period": "today"})])


def paths(value, prefix=""):
    """Every key path in a reply; list items share one path, so a list of steps of two kinds gives both kinds' keys.
    A tool's arguments are whatever that tool takes, so they count as one value."""
    if isinstance(value, dict):
        return {prefix} | {
            p for key, item in value.items() for p in paths(None if key == "arguments" else item, f"{prefix}.{key}")
        }
    if isinstance(value, list):
        return {prefix} | {p for item in value for p in paths(item, f"{prefix}[]")}
    return {prefix}


def jokes(messages, info):
    return ModelResponse([TextPart("Why did the bicycle fall over? It was two-tired!")])


@pytest.fixture
def client(outbox, budget, jakim):
    def build(model, version="v1"):
        return TestClient(create_app(PrayerAgent(version, budget, jakim=jakim, model=FunctionModel(model))))

    return build


def test_steps_are_model_and_tool_calls_in_order_each_with_its_own_numbers(client):
    happened = client(answers).post("/ask", json=ASK).json()["happened"]
    assert [step["kind"] for step in happened["steps"]] == ["model", "tool", "model"]
    first, tool, last = happened["steps"]
    assert first["input_tokens"] > 0 and first["ms"] >= 0
    assert (tool["name"], tool["status"], tool["error"]) == ("get_prayer_times", "OK!", None)
    assert tool["ms"] >= 0 and tool["payload_bytes"] > 0
    assert sum(s["input_tokens"] for s in (first, last)) == happened["input_tokens"]


def test_a_tool_call_over_the_limit_is_marked_on_its_step(client):
    steps = client(loops).post("/ask", json=ASK).json()["happened"]["steps"]
    assert steps[-1]["kind"] == "tool" and steps[-1]["error"] == "ToolBudgetExceeded"


@pytest.mark.parametrize(("fixture", "model", "status"), [
    ("answer", answers, 200), ("clarify", asks_back, 200), ("failed", loops, 502),
])
def test_the_web_fixtures_have_the_shape_the_agent_sends(client, fixture, model, status):
    response = client(model).post("/ask", json=ASK)
    expected = json.loads((FIXTURES / f"{fixture}.json").read_text())
    assert response.status_code == status
    assert paths(response.json()) == paths(expected)


def test_the_refused_fixture_has_the_shape_and_the_words_the_agent_sends(client):
    response = client(jokes, "v3.1").post("/ask", json=ASK)
    expected = json.loads((FIXTURES / "refused.json").read_text())
    assert response.status_code == 200 and paths(response.json()) == paths(expected)
    assert (response.json()["refused"], response.json()["answer"]) == (True, expected["answer"])


def test_the_budget_fixture_has_the_shape_the_agent_sends(client, budget):
    budget.record("70b", 10**9, 0)
    response = client(answers).post("/ask", json=ASK)
    assert paths(response.json()) == paths(json.loads((FIXTURES / "budget.json").read_text()))
