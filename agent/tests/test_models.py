"""The Workers AI route over a fake network: what is sent, what is counted, and which 429 ends the day."""

import asyncio
import json

import httpx2
import pytest
from pydantic_ai.exceptions import ModelHTTPError

from masuk_waktu.agent import PrayerAgent
from masuk_waktu.budget import QuotaReached, is_quota_error, neurons
from masuk_waktu.models import workers_ai
from masuk_waktu.observability import traced_run
from masuk_waktu.settings import config

USED_UP = {"errors": [{"code": 3036, "message": "You have used up your daily free allocation of 10,000 neurons."}]}
BUSY = {"errors": [{"code": 3040, "message": "Capacity temporarily exceeded, please try again."}]}


def completion(message, tokens):
    return {
        "id": "c1", "object": "chat.completion", "created": 1, "model": "m",
        "choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant"} | message}],
        "usage": {"prompt_tokens": tokens[0], "completion_tokens": tokens[1], "total_tokens": sum(tokens)},
    }


TOOL_CALL = {"content": None, "tool_calls": [{"id": "t1", "type": "function", "function": {
    "name": "get_prayer_times", "arguments": '{"zone": "JHR02", "period": "today"}'}}]}


@pytest.fixture
def ask(monkeypatch, budget, jakim):
    monkeypatch.setenv("CF_ACCOUNT_ID", "acct")
    monkeypatch.setenv("CF_API_TOKEN", "secret-token")
    monkeypatch.setitem(config("models"), "max_retries", 0)

    def go(*replies):
        sent, left = [], list(replies)

        def answer(request):
            sent.append((str(request.url), json.loads(request.content)))
            status, body = left.pop(0)
            return httpx2.Response(status, json=body)

        async def run():
            model = workers_ai("8b", httpx2.AsyncClient(transport=httpx2.MockTransport(answer)))
            with traced_run("v1", "8b"):
                return await PrayerAgent("v1", budget, alias="8b", jakim=jakim, model=model).ask("Maghrib?")

        return asyncio.run(run()), sent

    return go


def test_request_and_count(ask, outbox, budget):
    run, sent = ask((200, completion(TOOL_CALL, (300, 20))), (200, completion({"content": "ok"}, (900, 30))))
    url, body = sent[0]
    agent = config("agent")
    assert url == "https://api.cloudflare.com/client/v4/accounts/acct/ai/v1/chat/completions"
    assert body["model"] == config("models")["models"]["8b"]["id"]
    assert (body["max_tokens"], body["temperature"]) == (agent["max_tokens"], agent["temperature"])
    assert "max_completion_tokens" not in body
    assert (run.model_calls, run.input_tokens, run.output_tokens) == (2, 1200, 50)
    assert run.neurons == pytest.approx(neurons("8b", 1200, 50)) and budget.spent() == pytest.approx(run.neurons)
    chats = [span["attributes"] for span in outbox.spans() if span["attributes"].get("sentry.op") == "gen_ai.chat"]
    assert [chat["gen_ai.usage.input_tokens"] for chat in chats] == [300, 900]  # no second span from the OpenAI client
    assert {chat["gen_ai.provider.name"] for chat in chats} == {"cloudflare"}
    assert "secret-token" not in outbox.text()


def test_a_tool_call_turn_goes_back_with_text_content(ask):
    """Workers AI answers HTTP 400 (code 5006) to an assistant message whose content is null."""
    _, sent = ask((200, completion(TOOL_CALL, (300, 20))), (200, completion({"content": "ok"}, (900, 30))))
    turn = next(message for message in sent[1][1]["messages"] if message["role"] == "assistant")
    assert turn["tool_calls"] and turn["content"] == ""


def test_a_used_up_day_stops_the_run_but_a_busy_model_does_not_end_the_day(ask):
    with pytest.raises(QuotaReached):
        ask((429, USED_UP))
    with pytest.raises(ModelHTTPError) as busy:
        ask((429, BUSY))
    assert busy.value.status_code == 429


@pytest.mark.parametrize("body, expected", [
    (USED_UP, True), (BUSY, False), ({"code": "3036"}, True), (None, False), ("slow down", False),
    ("AiError: you have used up your daily free allocation", True),
])
def test_quota_errors(body, expected):
    assert is_quota_error(body) is expected
