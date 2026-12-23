"""What Sentry has for the off-script runs: read back once per trace, kept without prompts or answers.

`eval/offscript.py --pull` calls `pull`; its section of docs/MEASUREMENTS.md is written from the kept files.
"""

import json
import os
from collections import Counter
from pathlib import Path
from typing import Any

from masuk_waktu.settings import config

from .score import table
from .sentry_pull import NEXT, options
from .settings import ROOT

FIELDS = ("span.op", "environment", "release")


def folder() -> Path:
    return ROOT / options()["dir"] / "offscript"


def spans_of(client: Any, trace_id: str) -> list[dict[str, Any]]:
    """The agent's spans of one trace. One trace per request: the API's pages have no fixed order, so spans of a longer
    list would be missed on one page and counted twice on the next."""
    ops = ",".join(config("sentry")["api"]["required_ops"])
    response = client.get(
        f"{config('sentry')['api']['base_url']}/organizations/{os.environ['SENTRY_ORG']}/events/",
        params=[("dataset", "spans"), ("statsPeriod", options()["stats_period"]), ("per_page", str(options()["per_page"])),
                ("query", f"trace:{trace_id} span.op:[{ops}]"), *[("field", name) for name in FIELDS]],
    )
    response.raise_for_status()
    if NEXT.search(response.headers.get("link", "")):
        raise ValueError(f"trace {trace_id} has more than one page of agent spans")
    return response.json()["data"]


def summarise(spans: list[dict[str, Any]]) -> dict[str, Any]:
    """One trace: its environment, its release and how many spans it has of each kind an agent run makes."""
    ops = Counter(span["span.op"] for span in spans)
    return {"environment": spans[0]["environment"], "release": spans[0]["release"],
            **{op: ops[op] for op in config("sentry")["api"]["required_ops"]}}


def pull(client: Any, runs: dict[str, list[dict[str, Any]]], out: Path) -> dict[str, int]:
    """Adds the traces not kept yet; returns how many of each run's traces Sentry has."""
    out.mkdir(parents=True, exist_ok=True)
    have = {}
    for run, rows in runs.items():
        target = out / f"{run}.json"
        kept = read(target)
        for trace_id in [row["trace_id"] for row in rows if row["trace_id"] and row["trace_id"] not in kept]:
            if spans := spans_of(client, trace_id):
                kept[trace_id] = summarise(spans)
        target.write_text(json.dumps({"run": run, "traces": dict(sorted(kept.items()))}, indent=1) + "\n", encoding="utf-8")
        have[run] = len(kept)
    return have


def read(file: Path) -> dict[str, dict[str, Any]]:
    return json.loads(file.read_text(encoding="utf-8"))["traces"] if file.exists() else {}


def render(runs: dict[str, list[dict[str, Any]]], out: Path) -> list[str]:
    """The part of the section that comes from Sentry, not from the result files."""
    body = []
    for run, rows in runs.items():
        traces = read(out / f"{run}.json")
        if not traces:
            continue
        without = [row for row in rows if row["trace_id"] in traces and not traces[row["trace_id"]]["gen_ai.execute_tool"]]
        body.append([f"`{run}`", ", ".join(sorted({t["release"] for t in traces.values()})),
                     ", ".join(sorted({t["environment"] for t in traces.values()})), f"{len(traces)}/{len(rows)}", len(without),
                     ", ".join(f"{k} {v}" for k, v in Counter(row["expect"] for row in without).most_common()) or "none"])
    if not body:
        return []
    return ["", "Read back from the Sentry API, trace by trace. No tool = the trace has no `gen_ai.execute_tool` span, whatever the "
            "visitor was shown; the last column says what those questions called for.", "",
            *table(["Run", "Release in Sentry", "Environment", "Traces in Sentry", "Traces with no tool", "What the question called for"], body)]
