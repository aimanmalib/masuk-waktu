"""Creates the one issue alert and the one dashboard PRD 4.4 asks for, through the Sentry API. Safe to run again.

    uv run --project agent python scripts/sentry_setup.py           # what exists, what would be created
    uv run --project agent python scripts/sentry_setup.py --apply   # create what is missing

Both are found by name: an existing alert is left as it is, and an existing dashboard only gets the widgets it lacks. Their shape lives in agent/config/sentry.json "setup".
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
    """The dashboard: one table widget per number the write-up compares across releases."""
    board = setup["dashboard"]
    widgets = []
    for index, widget in enumerate(board["widgets"]):
        fields = widget["columns"] + widget["aggregates"]
        widgets.append({
            "title": widget["title"], "displayType": widget["display"], "widgetType": "spans", "interval": "1h",
            "layout": {"x": (index % 2) * 3, "y": (index // 2) * 2, "w": 3, "h": 2, "minH": 2},
            "queries": [{"name": "", "fields": fields, "columns": widget["columns"], "aggregates": widget["aggregates"],
                         "conditions": widget["conditions"], "orderby": ""}],
        })
    return {"title": board["title"], "projects": [project_id], "period": board["period"], "widgets": widgets}


def missing_widgets(board: dict[str, Any], wanted: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The wanted widgets whose title is not on the board yet."""
    there = {widget["title"] for widget in board["widgets"]}
    return [widget for widget in wanted if widget["title"] not in there]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--apply", action="store_true", help="create what is missing")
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
            if missing := missing_widgets(board, wanted):
                if args.apply:  # the API replaces the whole list, so the widgets there now are sent back with their ids
                    board = call("PUT", f"/organizations/{org}/dashboards/{board['id']}/",
                                 json={"title": board["title"], "widgets": board["widgets"] + missing})
                ids = {widget["title"]: widget["id"] for widget in board["widgets"]}
                for title in (widget["title"] for widget in missing):
                    print(f"widget    created id {ids[title]}  {title}" if args.apply else f"widget    missing  {title}")
        elif args.apply:
            print(f"dashboard created id {call('POST', f'/organizations/{org}/dashboards/', json=dashboard_body(setup, int(project['id'])))['id']}")
        else:
            print("dashboard missing (run with --apply)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
