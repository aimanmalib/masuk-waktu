"""Config files agree with each other, and the pinned packages work together."""

import sentry_sdk
from pydantic_ai import Agent
from pydantic_ai.models.test import TestModel
from sentry_sdk.ai import set_conversation_id
from sentry_sdk.integrations.fastapi import FastApiIntegration
from sentry_sdk.integrations.pydantic_ai import PydanticAIIntegration
from sentry_sdk.transport import Transport

from masuk_waktu.settings import config


def test_every_version_and_the_demo_use_a_known_model():
    agent, models = config("agent"), config("models")["models"]
    assert set(agent["versions"]) == {"v1", "v2", "v3"}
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
    limits = config("limits")
    assert set(limits["daily_neurons"]) == {"eval", "demo", "dev"}
    assert sum(limits["daily_neurons"].values()) < limits["free_neurons_per_day"]


def test_jakim_is_asked_politely_and_without_identity():
    jakim = config("jakim")
    assert jakim["user_agent"] == "masuk-waktu/1.0"
    assert jakim["min_interval_seconds"] >= 1
    assert set(jakim["cache_valid_until"]) == set(jakim["periods"])
    assert all(set(names) == {"ms", "en"} for names in jakim["prayers"].values())


class Outbox(Transport):
    """Keeps envelopes in memory; nothing leaves the machine."""

    def __init__(self, options=None):
        super().__init__(options)
        self.sent: list[str] = []

    def capture_envelope(self, envelope):
        self.sent += [item.get_bytes().decode() for item in envelope.items]


def test_pinned_sentry_records_a_pydantic_ai_run():
    outbox = Outbox()
    sentry_sdk.init(
        dsn="https://public@example.invalid/1",
        transport=outbox,
        traces_sample_rate=1.0,
        integrations=[PydanticAIIntegration(), FastApiIntegration()],
    )
    try:
        set_conversation_id("test-conversation")
        assert Agent(TestModel(custom_output_text="ok"), name="probe").run_sync("hi").output == "ok"
        sentry_sdk.flush()
    finally:
        sentry_sdk.init()
    sent = " ".join(outbox.sent)
    for expected in ("invoke_agent", "gen_ai.usage.input_tokens", "gen_ai.request.model", "test-conversation"):
        assert expected in sent
