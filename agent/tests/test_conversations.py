"""Conversations offline: a follow-up reuses the zone and the earlier turns, and the store keeps to its limits."""

import asyncio

import pytest
from fastapi.testclient import TestClient
from pydantic_ai.messages import ModelResponse, TextPart, ToolCallPart, UserPromptPart

from masuk_waktu.agent import PrayerAgent
from masuk_waktu.api import create_app
from masuk_waktu.conversations import Conversation, Conversations
from masuk_waktu.observability import traced_run
from masuk_waktu.settings import config
from test_agent_v3 import jakim, maghrib, retried, returned, script, text, tool  # noqa: F401 (jakim is a fixture)

LIMITS = config("agent")["conversation"]


def turn(model, budget, jakim, question, conversation, run=None):  # noqa: F811
    async def go():
        with traced_run("v3", "70b", {"eval.case": "talk-test"}):
            return await PrayerAgent("v3", budget, jakim=jakim, model=model).ask(question, run, conversation)

    return asyncio.run(go())


def questions(messages):
    return [part.content for message in messages for part in message.parts if isinstance(part, UserPromptPart)]


def first_turn(jakim):  # noqa: F811
    return script(
        tool("find_zone", place="Johor Bahru"),
        tool("get_prayer_times", zone="JHR02", date="2026-12-16"),
        text(f"Maghrib di Johor Bahru pukul {maghrib(jakim)}."),
    )


def test_tomorrow_reuses_the_zone_without_asking_again(budget, jakim):  # noqa: F811
    talk = Conversation()
    turn(first_turn(jakim), budget, jakim, "Pukul berapa Maghrib di Johor Bahru hari ini?", talk)
    tomorrow = maghrib(jakim, "week", 1)
    model = script(tool("get_prayer_times", zone="JHR02", date="2026-12-17"), text(f"Esok pukul {tomorrow}."))
    run = turn(model, budget, jakim, "Esok?", talk)
    assert questions(model.seen[0]) == ["Pukul berapa Maghrib di Johor Bahru hari ini?", "Esok?"]
    assert [call.name for call in run.tool_calls] == ["get_prayer_times"] and run.tool_calls[0].status == "OK!"
    assert not any(retried(part) for part in returned(model, 1))
    assert (run.zone, run.day.day.isoformat(), run.answer) == ("JHR02", "2026-12-17", f"Esok pukul {tomorrow}.")
    assert len(talk.turns) == 2 and talk.resolved == {"JHR02"}


def test_without_the_conversation_the_same_follow_up_must_look_the_place_up(budget, jakim):  # noqa: F811
    model = script(tool("get_prayer_times", zone="JHR02", date="2026-12-17"), text("?"))
    turn(model, budget, jakim, "Esok?", None)
    assert questions(model.seen[0]) == ["Esok?"]
    [retry] = returned(model, 1)
    assert retried(retry) and "Call find_zone for the place first" in str(retry.content)


def test_a_failed_turn_is_not_remembered(budget, jakim):  # noqa: F811
    talk = Conversation()
    with pytest.raises(Exception):
        turn(script(tool("get_prayer_times", zone="JHR02", date="2026-12-16")), budget, jakim, "Maghrib?", talk)
    assert talk.turns == [] and talk.resolved == set()


def test_the_model_sees_only_the_latest_whole_turns():
    talk = Conversation()
    for number in range(LIMITS["max_turns"] + 2):
        talk.add([ModelResponse([TextPart(f"turn {number}")])], at=0)
    assert len(talk.turns) == LIMITS["max_turns"]
    assert [message.parts[0].content for message in talk.history()][0] == "turn 2"


def test_an_idle_conversation_is_forgotten_after_the_ttl():
    now = [0.0]
    store = Conversations(clock=lambda: now[0])
    store.get("talk-a").resolved.add("JHR02")
    now[0] += LIMITS["ttl_minutes"] * 60
    assert store.get("talk-a").resolved == {"JHR02"}
    now[0] += LIMITS["ttl_minutes"] * 60 + 1
    assert store.get("talk-a").resolved == set() and list(store.open) == ["talk-a"]


def test_the_service_carries_a_conversation_by_its_id(outbox, budget, jakim):  # noqa: F811
    seen = []

    def reply(messages, info):
        if isinstance(messages[-1].parts[-1], UserPromptPart):
            seen.append(questions(messages))
            return ModelResponse([ToolCallPart("get_prayer_times", {"zone": "JHR02", "period": "today"})])
        return ModelResponse([TextPart("Maghrib.")])

    from pydantic_ai.models.function import FunctionModel

    client = TestClient(create_app(PrayerAgent("v1", budget, jakim=jakim, model=FunctionModel(reply))))
    client.post("/ask", json={"question": "Maghrib di Johor Bahru?", "conversation_id": "talk-0001"})
    client.post("/ask", json={"question": "Esok?", "conversation_id": "talk-0001"})
    client.post("/ask", json={"question": "Isyak?", "conversation_id": "talk-0002"})
    assert seen == [["Maghrib di Johor Bahru?"], ["Maghrib di Johor Bahru?", "Esok?"], ["Isyak?"]]
