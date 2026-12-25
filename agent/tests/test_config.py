"""Config files agree with each other, and the pinned packages work together."""

import json

from pydantic_ai import Agent
from pydantic_ai.models.test import TestModel
from sentry_sdk.ai import set_conversation_id

from masuk_waktu.settings import CONFIG_DIR, config


def test_every_version_and_the_demo_use_a_known_model():
    agent, models = config("agent"), config("models")["models"]
    assert set(agent["versions"]) == {"v1", "v2", "v3", "v3.1", "v3.2"}
    assert all(version["model"] in models for version in agent["versions"].values())
    assert agent["demo"]["version"] in agent["versions"] and agent["demo"]["model"] in models


def test_releases_are_distinct():
    releases = [version["release"] for version in config("agent")["versions"].values()]
    assert len(set(releases)) == len(releases)


def test_models_have_workers_ai_ids_and_rates():
    for model in config("models")["models"].values():
        assert model["id"].startswith("@cf/")
        for rate in (model["neurons_per_m_input"], model["neurons_per_m_output"]):
            assert rate is None or rate > 0


def test_daily_caps_stay_under_the_free_allocation():
    limits = json.loads((CONFIG_DIR / "limits.json").read_text(encoding="utf-8"))  # the live file, not the test caps
    assert set(limits["daily_neurons"]) == {"eval", "demo", "canary", "dev"}
    assert sum(limits["daily_neurons"].values()) < limits["free_neurons_per_day"]


def test_jakim_is_asked_politely_and_without_identity():
    jakim = config("jakim")
    assert jakim["user_agent"] == "masuk-waktu/1.0"
    assert jakim["min_interval_seconds"] >= 1
    assert set(jakim["cache_valid_until"]) == {*jakim["periods"], *jakim["day_only_periods"]}
    every = {*jakim["periods"], *jakim["day_only_periods"]}
    assert all(order and set(order) <= every for order in jakim["day_periods"].values())
    assert all(set(names) == {"ms", "en"} for names in jakim["prayers"].values())


def test_pinned_sentry_records_a_pydantic_ai_run(outbox):
    set_conversation_id("test-conversation")
    assert Agent(TestModel(custom_output_text="ok"), name="probe").run_sync("hi").output == "ok"
    spans = {span["attributes"]["sentry.op"]: span["attributes"] for span in outbox.spans()}
    assert "gen_ai.invoke_agent" in spans
    assert {"gen_ai.usage.input_tokens", "gen_ai.request.model"} <= set(spans["gen_ai.chat"])
    assert spans["gen_ai.chat"]["gen_ai.conversation.id"] == "test-conversation"


def test_after_the_last_evaluation_run_the_demo_has_the_cap():
    # PRD 4.5: once the evaluation runs are over, their Neurons go to the demo (D32), less the canary's share (D41).
    caps = json.loads((CONFIG_DIR / "limits.json").read_text(encoding="utf-8"))["daily_neurons"]
    assert caps["demo"] > caps["canary"] > caps["eval"] == 0
