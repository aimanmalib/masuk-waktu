"""Creates the one issue alert and the one dashboard the config asks for, through the Sentry API. Safe to run again.

    uv run --project agent python scripts/sentry_setup.py           # what exists, what would change
    uv run --project agent python scripts/sentry_setup.py --apply   # create what is missing, bring the widgets in line

Both are found by name. An existing alert is left as it is. On an existing dashboard, widgets are found by title: one it lacks is added,
one that differs from the config (size, place, query, chart type) is changed in place under its own id, and a widget the config does not
name is left alone. Their shape lives in agent/config/sentry.json "setup".
Needs SENTRY_ORG, SENTRY_PROJECT and SENTRY_AUTH_TOKEN (alerts:write, org:write). Prints ids, never the token.
"""

import argparse
import os
import sys
from pathlib import Path
from typing import Any

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "agent"))
from masuk_waktu.settings import config  # noqa: E402


def alert_body(setup: dict[str, Any], detector_id: str) -> dict[str, Any]:
    """A workflow: a new issue in the demo environment sends an e-mail to the account (its only member)."""
    alert = setup["alert"]
    return {
        "name": alert["name"],
        "enabled": True,
        "environment": alert["environment"],
        "config": {"frequency": 0},
        "detectorIds": [detector_id],
        "triggers": {"logicType": "any-short", "conditions": [{"type": alert["trigger"], "comparison": True, "conditionResult": True}], "actions": []},
        "actionFilters": [{
            "logicType": "any-short",
            "conditions": [],
            "actions": [{"type": "email", "integrationId": None, "data": {"fallthroughType": alert["email"]["fallthroughType"]},
                         "config": {"targetType": alert["email"]["targetType"], "targetIdentifier": None}}],
        }],
    }


def dashboard_body(setup: dict[str, Any], project_id: int) -> dict[str, Any]:
    """The dashboard: one widget per number the write-up compares across releases, and the canary by day."""
    board = setup["dashboard"]
    widgets = []
    for widget in board["widgets"]:
        fields = widget["columns"] + widget["aggregates"]
        widgets.append({
            "title": widget["title"], "description": widget.get("description"), "displayType": widget["display"], "widgetType": "spans",
            "interval": widget.get("interval", board["interval"]), "limit": widget.get("limit"),
            "layout": {**widget["layout"], "minH": board["min_height"]},
            "queries": [{"name": "", "fields": fields, "columns": widget["columns"], "aggregates": widget["aggregates"],
                         "conditions": widget["conditions"], "orderby": widget.get("orderby", "")}],
        })
    return {"title": board["title"], "projects": [project_id], "period": board["period"], "widgets": widgets}


def same(there: Any, wanted: Any) -> bool:
    """Whether everything wanted is there already; what the API adds of its own (ids, defaults) does not count as a difference."""
    if isinstance(wanted, dict):
        return isinstance(there, dict) and all(same(there.get(key), value) for key, value in wanted.items())
    if isinstance(wanted, list):
        return isinstance(there, list) and len(there) == len(wanted) and all(map(same, there, wanted))
    return (there or None) == (wanted or None)


def in_line(there: dict[str, Any], wanted: dict[str, Any]) -> dict[str, Any]:
    """The widget as the config wants it, under the ids it has: a widget sent without its id would be made anew."""
    queries = [{**({"id": old["id"]} if "id" in old else {}), **new}
               for old, new in zip(there["queries"], wanted["queries"], strict=True)]
    return {"id": there["id"], **wanted, "queries": queries}


def plan(board: dict[str, Any], wanted: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], dict[str, str]]:
    """The whole widget list to send, and what happens to each title that changes. The API drops every widget that is not sent."""
    by_title, there = {widget["title"]: widget for widget in wanted}, {widget["title"] for widget in board["widgets"]}
    widgets, changes = [], {}
    for widget in board["widgets"]:
        target = by_title.get(widget["title"])
        if target is None or same(widget, target):
            widgets.append(widget)
        else:
            widgets.append(in_line(widget, target))
            changes[widget["title"]] = "changed"
    for widget in wanted:
        if widget["title"] not in there:
            widgets.append(widget)
            changes[widget["title"]] = "created"
    return widgets, changes


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--apply", action="store_true", help="create what is missing and change what differs")
    args = parser.parse_args(argv)
    api, setup = config("sentry")["api"]["base_url"], config("sentry")["setup"]
    org, slug = os.environ["SENTRY_ORG"], os.environ["SENTRY_PROJECT"]
    with httpx.Client(headers={"Authorization": f"Bearer {os.environ['SENTRY_AUTH_TOKEN']}"}, timeout=30) as client:
        def call(method: str, path: str, **kwargs: Any) -> Any:
            response = client.request(method, f"{api}{path}", **kwargs)
            if response.is_error:
                sys.exit(f"{method} {path.replace(org, '<org>')}: HTTP {response.status_code} {response.text[:300]}")
            return response.json()

        project = call("GET", f"/projects/{org}/{slug}/")
        detectors = call("GET", f"/organizations/{org}/detectors/", params={"project": project["id"]})
        detector = next(d["id"] for d in detectors if d["type"] == setup["alert"]["detector_type"])
        alerts = [w for w in call("GET", f"/organizations/{org}/workflows/") if w["name"] == setup["alert"]["name"]]
        boards = [d for d in call("GET", f"/organizations/{org}/dashboards/") if d["title"] == setup["dashboard"]["title"]]

        if alerts:
            print(f"alert     exists  id {alerts[0]['id']}")
        elif args.apply:
            print(f"alert     created id {call('POST', f'/organizations/{org}/workflows/', json=alert_body(setup, detector))['id']}")
        else:
            print("alert     missing (run with --apply)")
        if boards:
            board = call("GET", f"/organizations/{org}/dashboards/{boards[0]['id']}/")
            print(f"dashboard exists  id {board['id']}")
            wanted = dashboard_body(setup, int(project["id"]))["widgets"]
            widgets, changes = plan(board, wanted)
            if changes and args.apply:
                board = call("PUT", f"/organizations/{org}/dashboards/{board['id']}/", json={"title": board["title"], "widgets": widgets})
            ids = {widget["title"]: widget["id"] for widget in board["widgets"]}
            for title, change in changes.items():
                print(f"widget    {change} id {ids[title]}  {title}" if args.apply else f"widget    to be {change}  {title}")
        elif args.apply:
            print(f"dashboard created id {call('POST', f'/organizations/{org}/dashboards/', json=dashboard_body(setup, int(project['id'])))['id']}")
        else:
            print("dashboard missing (run with --apply)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
