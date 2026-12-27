"""Writes data/stage.json for /stage from the committed result files and the spans Sentry recorded for them.

    uv run --project agent python -m eval.export_stage --pull   # read missing traces from Sentry into eval/traces
    uv run --project agent python -m eval.export_stage          # rewrite data/stage.json from committed files only
    uv run --project agent python -m eval.export_stage --check  # fail if data/stage.json is stale

For each case and version the newest golden run of that version's model is replayed, unless eval/stage_spec.json pins
one by name. A version with no run yet, or a pinned run that is not there, is written as pending, never filled in. --pull needs SENTRY_ORG and SENTRY_AUTH_TOKEN and only reads.
"""

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

from masuk_waktu.settings import config, data

from .judge import times_in
from .score import by_version, load
from .settings import ROOT, path
from .unsourced import unsourced

SPEC = ROOT / "eval" / "stage_spec.json"
FIELDS = ["span.op", "span.description", "span.status", "span.duration", "precise.start_ts",
          "gen_ai.usage.input_tokens", "gen_ai.usage.output_tokens", "gen_ai.request.model",
          "gen_ai.tool.name", "gen_ai.tool.input", "gen_ai.tool.output"]


def spec() -> dict[str, Any]:
    return json.loads(SPEC.read_text(encoding="utf-8"))


def stage_alias(version: str) -> str:
    """The model a version is shown with: its own model, or the demo model for the demo version."""
    agent = config("agent")
    return agent["demo"]["model"] if agent["demo"]["version"] == version else agent["versions"][version]["model"]


def picked(runs: dict[str, list[dict[str, Any]]], version: str, case: str) -> dict[str, Any] | None:
    """The pinned run's golden answer to `case`, or the newest by `version` on its stage model (names sort by time)."""
    alias, pinned = stage_alias(version), spec()["pinned"].get(case, {}).get(version)
    for name in sorted(runs, reverse=True):
        rows = runs[name]
        if pinned and Path(name).stem != pinned:
            continue
        if rows and (rows[0]["version"], rows[0]["alias"], rows[0]["set"]) == (version, alias, "golden"):
            for row in rows:
                if row["case"] == case:
                    return row
    return None


def trimmed(span: dict[str, Any]) -> dict[str, Any]:
    """The parts of one span the stage shows; no URLs or account ids (the http.client spans are dropped)."""
    output = span.get("gen_ai.tool.output")
    return {
        "op": span["span.op"], "status": span["span.status"], "ms": round(span["span.duration"], 1),
        "start": span["precise.start_ts"], "model": span.get("gen_ai.request.model"),
        "tokens_in": span.get("gen_ai.usage.input_tokens"), "tokens_out": span.get("gen_ai.usage.output_tokens"),
        "tool": span.get("gen_ai.tool.name"), "input": span.get("gen_ai.tool.input"), "output": output,
        "bytes": len(output.encode("utf-8")) if output else None,
    }


def pull(trace_id: str, folder: Path) -> None:
    """Reads one trace's spans from the Sentry API into eval/traces/<trace id>.json, once."""
    import httpx

    target = folder / f"{trace_id}.json"
    if target.exists():
        return
    api, s = config("sentry")["api"], spec()
    response = httpx.get(
        f"{api['base_url']}/organizations/{os.environ['SENTRY_ORG']}/events/",
        headers={"Authorization": f"Bearer {os.environ['SENTRY_AUTH_TOKEN']}"}, timeout=30,
        params=[("dataset", "spans"), ("query", f"trace:{trace_id}"), ("statsPeriod", s["stats_period"]),
                ("per_page", "100"), *[("field", name) for name in FIELDS]],
    )
    response.raise_for_status()
    kept = sorted((trimmed(span) for span in response.json()["data"] if span["span.op"] in s["keep_ops"]),
                  key=lambda span: span["start"])
    folder.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps({"trace_id": trace_id, "spans": kept}, indent=1) + "\n", encoding="utf-8")


def pace(ms: float | None) -> int:
    replay = spec()["replay"]
    return int(min(max(ms or 0, replay["min_ms"]), replay["max_ms"]))


def reply_status(output: str | None) -> str | None:
    """What JAKIM said instead of sending a timetable ("NO_RECORD!"), from the tool result; None when it sent one."""
    found = json.loads(output) if output else {}
    return refused(found.get("status"))


def refused(status: str | None) -> str | None:
    return None if status == "OK!" else status


def steps_from_trace(spans: list[dict[str, Any]]) -> list[dict[str, Any]]:
    found = []
    for span in spans:
        tool = span["op"] == "gen_ai.execute_tool"
        found.append({
            "kind": "tool" if tool else "chat", "tool": span["tool"],
            "args": json.loads(span["input"]) if tool and span["input"] else None,
            "bytes": span["bytes"], "tokensIn": span["tokens_in"], "tokensOut": span["tokens_out"],
            "ms": span["ms"], "paceMs": pace(span["ms"]), "ok": span["status"] == "ok",
            "reply": reply_status(span["output"]) if span["tool"] == "get_prayer_times" else None,
        })
    return found


def steps_from_result(row: dict[str, Any]) -> list[dict[str, Any]]:
    """No trace on file: the steps the result file knows (tool calls and their bytes), with no per-step timing."""
    chat = {"kind": "chat", "tool": None, "args": None, "bytes": None, "tokensIn": None, "tokensOut": None,
            "ms": None, "paceMs": pace(None), "ok": True, "reply": None}
    found = []
    for call in row["tool_calls"]:
        found += [chat, {**chat, "kind": "tool", "tool": call["name"], "args": call["arguments"],
                         "bytes": call["bytes"], "ok": call["status"] in (None, "OK!"),
                         "reply": refused(call["status"]) if call["name"] == "get_prayer_times" else None}]
    return [*found, chat]


def zone_name(code: str | None) -> str | None:
    return next((zone["text"] for zone in data("zones") if zone["code"] == code), None)


def truth(expected: dict[str, Any]) -> dict[str, Any]:
    """JAKIM's answer for the day a run was asked: runs of different versions were made on different days."""
    return {"zone": expected["zone"], "zoneName": zone_name(expected["zone"]), "time": expected["time"],
            "date": expected["date"]}


def replay(row: dict[str, Any], folder: Path) -> dict[str, Any]:
    trace = folder / f"{row['trace_id']}.json"
    steps = (steps_from_trace(json.loads(trace.read_text(encoding="utf-8"))["spans"]) if trace.exists()
             else steps_from_result(row))
    zones = [call["arguments"].get("zone") for call in row["tool_calls"] if call["name"] == "get_prayer_times"]
    times = times_in(row["answer"])
    return {
        "version": row["version"], "alias": row["alias"], "model": config("models")["models"][row["alias"]]["id"],
        "run": row["run"], "askedAt": row["asked_at"], "traceId": row["trace_id"], "source": "sentry" if
        trace.exists() else "result", "answer": row["answer"], "answerTime": times[0] if times else None,
        "zone": zones[-1] if zones else None, "zoneName": zone_name(zones[-1] if zones else None),
        "correct": row["correct"], "failure": row["failure"], "madeUp": unsourced(row), "latencyMs": row["latency_ms"],
        "tokensIn": row["input_tokens"], "tokensOut": row["output_tokens"], "neurons": row["neurons"],
        "truth": truth(row["expected"]), "steps": steps,
    }


def build(runs: dict[str, list[dict[str, Any]]], folder: Path) -> dict[str, Any]:
    s = spec()
    golden = {case["id"]: case for case in json.loads(path("golden").read_text(encoding="utf-8"))["cases"]}
    cases = []
    for case_id in s["cases"]:
        case, rows = golden[case_id], {v: picked(runs, v, case_id) for v in s["versions"]}
        expected = next((row["expected"] for row in rows.values() if row), None)
        cases.append({
            "id": case_id, "lang": case["lang"], "question": case["question"], "place": case["place"],
            "prayer": case["prayer"],
            "truth": expected and truth(expected),
            "runs": [replay(row, folder) if row else {"version": v, "alias": stage_alias(v), "pending": True}
                     for v, row in rows.items()],
        })
    measured = {(row["version"], row["alias"]): row for row in by_version(runs)}
    table = [measured.get((v, stage_alias(v))) or {"version": v, "alias": stage_alias(v), "pending": True}
             for v in s["versions"]]
    return {"_about": "Generated by eval/export_stage.py from eval/results and eval/traces. Do not edit by hand.",
            "cases": cases, "table": table, "noAnswer": no_answer(runs)}


def no_answer(runs: dict[str, list[dict[str, Any]]]) -> dict[str, dict[str, int]]:
    """The special questions that have no answer (ask back or decline): asked, given a time anyway, ended in an error."""
    found = {}
    for version in spec()["versions"]:
        rows = [row for rows in runs.values() for row in rows if row["set"] == "special" and row["expected"]["expect"] != "answer"
                and (row["version"], row["alias"]) == (version, stage_alias(version))]
        found[version] = {"asked": len(rows), "gaveTime": sum(bool(times_in(row["answer"])) for row in rows),
                          "errors": sum(row["failure"] == "error" for row in rows)}
    return found


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--pull", action="store_true", help="read missing traces from Sentry first")
    parser.add_argument("--check", action="store_true", help="check, do not write")
    args = parser.parse_args(argv)
    s, runs = spec(), load(path("results_dir"))
    folder, out = ROOT / s["traces_dir"], ROOT / s["out"]
    if args.pull:
        for case_id in s["cases"]:
            for version in s["versions"]:
                if row := picked(runs, version, case_id):
                    pull(row["trace_id"], folder)
    fresh = json.dumps(build(runs, folder), indent=1, ensure_ascii=False) + "\n"
    if args.check:
        if not out.exists() or out.read_text(encoding="utf-8") != fresh:
            print(f"{s['out']} is not what eval/export_stage.py writes; run python -m eval.export_stage", file=sys.stderr)
            return 1
        return 0
    out.write_text(fresh, encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
