"""Shared stand-ins: a Sentry transport that keeps everything in memory, and JAKIM answered from recorded files."""

import json
from pathlib import Path

import httpx
import pytest
import sentry_sdk
from sentry_sdk.transport import Transport

from masuk_waktu import observability
from masuk_waktu.budget import Budget
from masuk_waktu.jakim import JakimClient
from masuk_waktu.jakim_cache import Cache
from masuk_waktu.settings import config

FIXTURES = Path(__file__).parent / "fixtures" / "jakim"


def plain(value):
    """Sentry sends attributes as {"type": ..., "value": ...}; tests read the value."""
    return value["value"] if isinstance(value, dict) and "value" in value else value


class Outbox(Transport):
    """Keeps envelopes in memory; nothing leaves the machine."""

    def __init__(self, options=None):
        super().__init__(options)
        self.items = []

    def capture_envelope(self, envelope):
        self.items += [(item.type, json.loads(item.get_bytes())) for item in envelope.items]

    def spans(self):
        sentry_sdk.flush()
        found = [span for kind, body in self.items if kind == "span" for span in body["items"]]
        return [span | {"attributes": {k: plain(v) for k, v in span["attributes"].items()}} for span in found]

    def events(self):
        sentry_sdk.flush()
        return [body for kind, body in self.items if kind == "event"]

    def text(self):
        sentry_sdk.flush()
        return json.dumps(self.items)


# Caps the tests run under, fixed here so they do not follow the live file: after the last evaluation run the eval cap in
# agent/config/limits.json is 0 and every eval call would be refused (D32). test_config.py checks the live file itself.
TEST_CAPS = {"eval": 7200, "demo": 1800, "canary": 1200, "dev": 500}


@pytest.fixture(autouse=True)
def test_caps(monkeypatch):
    monkeypatch.setitem(config("limits"), "daily_neurons", dict(TEST_CAPS))


@pytest.fixture
def outbox():
    box = Outbox()
    observability.init("dev", "v1", dsn="https://public@example.invalid/1", transport=box)
    yield box
    sentry_sdk.init()


@pytest.fixture
def jakim(tmp_path):
    """JHR02 has recorded answers; every other zone is one JAKIM does not know."""

    def reply(request):
        zone, period = request.url.params["zone"], request.url.params["period"]
        name = f"{period}_JHR02" if zone == "JHR02" else "no_record_XXX99"
        return httpx.Response(200, text=(FIXTURES / f"{name}.json").read_text(encoding="utf-8"))

    return JakimClient(Cache(tmp_path / "cache.sqlite"), httpx.MockTransport(reply), sleep=lambda _: None)


@pytest.fixture
def budget(tmp_path):
    return Budget("dev", tmp_path / "ledger.sqlite")
