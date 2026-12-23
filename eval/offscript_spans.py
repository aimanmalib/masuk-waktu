"""What Sentry has for the off-script runs: read back once per trace, kept without prompts or answers.

`eval/offscript.py --pull` calls `pull`; its section of docs/MEASUREMENTS.md is written from the kept files.
"""

import json
import os
from collections import Counter
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from masuk_waktu.settings import config

from .score import table
from .sentry_pull import NEXT, options
from .settings import ROOT

FIELDS = ("trace", "span.op", "environment", "release")


def folder() -> Path:
    return ROOT / options()["dir"] / "offscript"


def pages(client: Any, trace_ids: list[str]) -> Iterator[dict[str, Any]]:
    """Every span of these traces, following the API's next-page links."""
    url: str | None = f"{config('sentry')['api']['base_url']}/organizations/{os.environ['SENTRY_ORG']}/events/"
    params: list[tuple[str, str]] | None = [
        ("dataset", "spans"), ("statsPeriod", options()["stats_period"]), ("per_page", str(options()["per_page"])),
        ("query", f"trace:[{','.join(trace_ids)}]"), *[("field", name) for name in FIELDS],
    ]
    while url:
        response = client.get(url, params=params)
        response.raise_for_status()
        yield from response.json()["data"]
        link = NEXT.search(response.headers.get("link", ""))
        url, params = (link[1], None) if link else (None, None)


def summarise(spans: Iterator[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Per trace: its environment, its release and how many spans it has of each kind an agent run makes."""
    found: dict[str, dict[str, Any]] = {}
    for span in spans:
        trace = found.setdefault(span["trace"], {"environment": span["environment"], "release": span["release"],
                                                 **dict.fromkeys(config("sentry")["api"]["required_ops"], 0)})
        if span["span.op"] in trace:
            trace[span["span.op"]] += 1
    return found


def pull(client: Any, runs: dict[str, list[dict[str, Any]]], out: Path) -> dict[str, int]:
    """Adds the traces not kept yet; returns how many of each run's traces Sentry has."""
    out.mkdir(parents=True, exist_ok=True)
    have = {}
    for run, rows in runs.items():
        target = out / f"{run}.json"
        kept = read(target)
        wanted = [row["trace_id"] for row in rows if row["trace_id"] and row["trace_id"] not in kept]
        for start in range(0, len(wanted), options()["batch"]):
            kept.update(summarise(pages(client, wanted[start:start + options()["batch"]])))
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
