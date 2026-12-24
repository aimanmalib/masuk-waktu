"""The alert and dashboard bodies scripts/sentry_setup.py sends, built from config, without the network."""

import json
import sys
from pathlib import Path

import httpx
import pytest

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


def test_the_dashboard_has_its_widgets_on_spans_for_this_project():
    body = sentry_setup.dashboard_body(SETUP, 7)
    assert body["title"] == SETUP["dashboard"]["title"] and body["projects"] == [7]
    widgets = body["widgets"]
    assert len(widgets) == 5 and {w["widgetType"] for w in widgets} == {"spans"}
    aggregates = [w["queries"][0]["aggregates"][0] for w in widgets]
    assert aggregates == ["count()", "avg(gen_ai.usage.input_tokens)", "p95(span.duration)", "count()", "count()"]
    assert any("release" in w["queries"][0]["columns"] for w in widgets)
    cells = [(x, y) for w in widgets for x in range(w["layout"]["x"], w["layout"]["x"] + w["layout"]["w"])
             for y in range(w["layout"]["y"], w["layout"]["y"] + w["layout"]["h"])]
    assert len(cells) == len(set(cells)) and max(x for x, _ in cells) < 6, "widgets overlap or leave the six columns"


def test_verdicts_of_every_release_are_counted_and_the_canary_is_drawn_by_day():
    """Release 3.1 was only ever judged by the canary, so a verdict table over the evaluation's spans alone would hide it."""
    verdicts, canary = (next(w for w in sentry_setup.dashboard_body(SETUP, 7)["widgets"] if w["title"].startswith(start))
                        for start in ("Answers judged correct", "Daily canary"))
    assert "span.op" not in verdicts["queries"][0]["conditions"]
    assert {"release", "span.op"} <= set(verdicts["queries"][0]["columns"]), "the canary's verdicts are told apart from the evaluation's"
    assert (canary["displayType"], canary["interval"]) == ("bar", "1d")
    assert f"span.op:{config('canary')['span']['op']}" in canary["queries"][0]["conditions"]


def saved(widgets: list[dict]) -> list[dict]:
    """Widgets as the API returns them: with ids, null for an empty text, and fields of its own."""
    return [{**w, "id": str(n), "dateCreated": "2026-12-17", "queries": [{**q, "id": f"q{n}", "orderby": q["orderby"] or None, "onDemand": []}
             for q in w["queries"]]} for n, w in enumerate(widgets)]


def run(monkeypatch, there: list[dict], *argv: str) -> list[tuple[str, str, dict]]:
    """Runs the script against a board that holds `there`; returns every request that would change something."""
    sent = []

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if request.method != "GET":
            sent.append((request.method, path, json.loads(request.content)))
            widgets = [{"id": "new"} | widget for widget in sent[-1][2]["widgets"]]
            return httpx.Response(200, json={"id": "8", "title": SETUP["dashboard"]["title"], "widgets": widgets})
        if path.endswith("/projects/org/proj/"):
            return httpx.Response(200, json={"id": "7"})
        if path.endswith("/detectors/"):
            return httpx.Response(200, json=[{"id": "1", "type": "error"}, {"id": "2", "type": "issue_stream"}])
        if path.endswith("/workflows/"):
            return httpx.Response(200, json=[{"id": "9", "name": SETUP["alert"]["name"]}])
        board = {"id": "8", "title": SETUP["dashboard"]["title"], "widgets": there}
        return httpx.Response(200, json=board if path.endswith("/dashboards/8/") else [board])

    real = httpx.Client
    monkeypatch.setattr(sentry_setup.httpx, "Client", lambda **kw: real(transport=httpx.MockTransport(handler), **kw))
    for name, value in (("SENTRY_ORG", "org"), ("SENTRY_PROJECT", "proj"), ("SENTRY_AUTH_TOKEN", "fixture")):
        monkeypatch.setenv(name, value)
    assert sentry_setup.main(list(argv)) == 0
    return sent


@pytest.fixture
def wanted() -> list[dict]:
    return sentry_setup.dashboard_body(SETUP, 7)["widgets"]


def test_a_second_run_changes_nothing(monkeypatch, capsys, wanted):
    assert run(monkeypatch, saved(wanted), "--apply") == []
    assert capsys.readouterr().out.split() == ["alert", "exists", "id", "9", "dashboard", "exists", "id", "8"]


def test_a_widget_the_board_lacks_is_added_and_the_others_keep_their_ids(monkeypatch, capsys, wanted):
    there = saved(wanted[:-1])
    [(method, path, body)] = run(monkeypatch, there, "--apply")
    assert (method, path.rsplit("/", 2)[1]) == ("PUT", "8") and body["widgets"] == there + wanted[-1:]
    assert "widget    created id new" in capsys.readouterr().out


def test_a_widget_that_differs_is_changed_under_its_own_id(monkeypatch, capsys, wanted):
    there = saved(wanted)
    there[0]["layout"] = {**there[0]["layout"], "h": 2}
    there[4]["queries"][0]["conditions"] = "span.op:other"
    own = {"id": "77", "title": "Added by hand", "queries": []}
    [(_, _, body)] = run(monkeypatch, [*there, own], "--apply")
    sent = body["widgets"]
    assert [w["id"] for w in sent] == ["0", "1", "2", "3", "4", "77"] and sent[5] == own, "a widget made by hand stays"
    assert sent[1:4] == there[1:4], "a widget already in line is sent back as it was"
    assert sent[0]["layout"] == wanted[0]["layout"]
    assert sent[4]["queries"][0] == {"id": "q4", **wanted[4]["queries"][0]}
    assert capsys.readouterr().out.count("widget    changed id") == 2


def test_without_apply_nothing_is_sent(monkeypatch, capsys, wanted):
    there = saved(wanted[:-1])
    there[0]["displayType"] = "line"
    assert run(monkeypatch, there) == []
    out = capsys.readouterr().out
    assert "to be changed" in out and "to be created" in out
