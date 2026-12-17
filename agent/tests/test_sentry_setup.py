"""The alert and dashboard bodies scripts/sentry_setup.py sends, built from config, without the network."""

import sys
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import sentry_setup  # noqa: E402
from masuk_waktu.settings import config  # noqa: E402

SETUP = config("sentry")["setup"]


def test_the_alert_e_mails_on_a_new_issue_in_demo_only():
    body = sentry_setup.alert_body(SETUP, "42")
    assert body["environment"] == "demo"
    assert body["detectorIds"] == ["42"]
    assert [c["type"] for c in body["triggers"]["conditions"]] == ["first_seen_event"]
    assert [a["type"] for f in body["actionFilters"] for a in f["actions"]] == ["email"]


def test_the_dashboard_has_the_four_widgets_on_spans_for_this_project():
    body = sentry_setup.dashboard_body(SETUP, 7)
    assert body["title"] == SETUP["dashboard"]["title"] and body["projects"] == [7]
    widgets = body["widgets"]
    assert len(widgets) == 4 and {w["widgetType"] for w in widgets} == {"spans"}
    aggregates = [w["queries"][0]["aggregates"][0] for w in widgets]
    assert aggregates == ["count()", "avg(gen_ai.usage.input_tokens)", "p95(span.duration)", "count()"]
    assert any("release" in w["queries"][0]["columns"] for w in widgets)
    assert len({(w["layout"]["x"], w["layout"]["y"]) for w in widgets}) == 4, "no two widgets on the same cell"


def test_a_second_run_creates_nothing(monkeypatch, capsys):
    """Both found by name: only GETs go out."""
    sent = []

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(request.method)
        path = request.url.path
        if path.endswith("/projects/org/proj/"):
            return httpx.Response(200, json={"id": "7"})
        if path.endswith("/detectors/"):
            return httpx.Response(200, json=[{"id": "1", "type": "error"}, {"id": "2", "type": "issue_stream"}])
        if path.endswith("/workflows/"):
            return httpx.Response(200, json=[{"id": "9", "name": SETUP["alert"]["name"]}])
        return httpx.Response(200, json=[{"id": "8", "title": SETUP["dashboard"]["title"]}])

    real = httpx.Client
    monkeypatch.setattr(sentry_setup.httpx, "Client", lambda **kw: real(transport=httpx.MockTransport(handler), **kw))
    monkeypatch.setenv("SENTRY_ORG", "org")
    monkeypatch.setenv("SENTRY_PROJECT", "proj")
    monkeypatch.setenv("SENTRY_AUTH_TOKEN", "fixture")
    assert sentry_setup.main(["--apply"]) == 0
    assert set(sent) == {"GET"}
    assert capsys.readouterr().out.split() == ["alert", "exists", "id", "9", "dashboard", "exists", "id", "8"]
