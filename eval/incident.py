"""The morning JAKIM's `week` period failed: what Sentry kept of the failed runs, and the same questions after the fix.

    uv run --project agent python -m eval.incident --before               # the failed runs, read back from Sentry
    uv run --project agent python -m eval.incident --ask                  # ask the live demo (spends Neurons), raw file
    uv run --project agent python -m eval.incident --keep eval/raw/<file> # add each answer's spans, keep it as evidence

The questions, trace ids and folder are in eval/incident.json. The right time is read from JAKIM here, not through the
agent or its cache, in two periods that must agree. Kept files are never rewritten. A request to any host but JAKIM's
is kept by host name only: the model provider's address holds an account id. --before and --keep need SENTRY_ORG and
SENTRY_AUTH_TOKEN.
"""

import argparse
import json
import os
import re
import sys
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import httpx

from masuk_waktu.jakim import JakimClient
from masuk_waktu.jakim_cache import Cache
from masuk_waktu.settings import config

from .canary import Site
from .canary import spec as canary_spec
from .judge import Truth, judge, truth
from .live import as_run
from .sentry_pull import NEXT
from .settings import ROOT, path

FIELDS = {"id": "id", "parent_span": "parent", "span.op": "op", "span.description": "what", "span.status": "status",
          "span.duration": "ms", "timestamp": "at", "release": "release", "environment": "environment",
          "gen_ai.tool.call.arguments": "arguments"}
URL = re.compile(r"https?://\S+")


def spec() -> dict[str, Any]:
    return json.loads((ROOT / "eval" / "incident.json").read_text(encoding="utf-8"))


def without_addresses(text: str) -> str:
    """URLs of other hosts than JAKIM's cut down to the host name."""
    jakim = urlsplit(config("jakim")["url"]).hostname
    return URL.sub(lambda url: url[0] if urlsplit(url[0]).hostname == jakim else str(urlsplit(url[0]).hostname), text)


def get(client: httpx.Client, address: str, params: list[tuple[str, str]] | None = None) -> httpx.Response:
    base = f"{config('sentry')['api']['base_url']}/organizations/{os.environ['SENTRY_ORG']}"
    return client.get(f"{base}/{address}/", params=params).raise_for_status()


def spans(client: httpx.Client, trace_id: str) -> list[dict[str, Any]]:
    """Every span of one trace, oldest first, under the short names of FIELDS; empty while Sentry has none."""
    response = get(client, "events", [("dataset", "spans"), ("statsPeriod", spec()["stats_period"]), ("per_page", "100"),
                                      ("query", f"trace:{trace_id}"), *[("field", name) for name in FIELDS]])
    if NEXT.search(response.headers.get("link", "")):
        raise ValueError(f"trace {trace_id} has more than one page of spans")
    out = []
    for row in response.json()["data"]:
        span = {short: row.get(name) for name, short in FIELDS.items()}
        span["what"], span["ms"] = without_addresses(span["what"] or ""), round(span["ms"], 1)
        out.append({key: value for key, value in span.items() if value is not None})
    return sorted(out, key=lambda span: (span["at"], span["op"], span["id"]))


def before(client: httpx.Client) -> dict[str, Any]:
    """The failed runs, the issue they made and whether the alert went off for it."""
    wanted = spec()["before"]
    issue = get(client, f"issues/{wanted['issue']}").json()
    fired = [row for row in get(client, f"workflows/{wanted['alert']}/group-history",
                                [("statsPeriod", spec()["stats_period"])]).json() if row["group"]["id"] == wanted["issue"]]
    return {
        "read_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "issue": {"id": issue["id"], "short_id": issue["shortId"], "title": issue["title"], "events": int(issue["count"]),
                  "first_seen": issue["firstSeen"], "last_seen": issue["lastSeen"]},
        "alert": {"id": wanted["alert"], "times_fired": sum(row["count"] for row in fired),
                  "last_fired": fired[0]["lastTriggered"] if fired else None},
        "traces": {trace_id: spans(client, trace_id) for trace_id in wanted["traces"]},
    }


def right_time(turn: dict[str, Any], jakim: JakimClient) -> Truth:
    """JAKIM's time for the turn, the same in every period of `truth_periods`."""
    today = jakim.now().date()
    day = today.fromordinal(today.toordinal() + turn["day_offset"])
    found = [truth(turn, jakim.fetch(turn["expected_zone"], period, True, day), today) for period in spec()["truth_periods"]]
    if len({one.time for one in found}) != 1:
        raise ValueError(f"{turn['id']}: JAKIM's periods disagree: {[one.time for one in found]}")
    return found[0]


def ask(site: Site, jakim: JakimClient) -> list[dict[str, Any]]:
    """Every conversation of the spec in turn, each answer judged. The right times are read first."""
    talks = spec()["conversations"]
    right = {turn["id"]: right_time(turn, jakim) for talk in talks for turn in talk["turns"]}
    rows, release = [], site.live()[2]
    for number, talk in enumerate(talks):
        conversation = f"incident-{int(time.time())}-{number}"
        for turn in talk["turns"]:
            site.wait_turn()
            asked_at = datetime.now(UTC).isoformat(timespec="seconds")
            status, reply, seconds = site.ask(turn["question"], talk["lang"], conversation)
            conversation = reply.get("conversation_id") or conversation
            happened, expected = reply.get("happened") or {}, right[turn["id"]]
            answer = {"answer": reply.get("answer"), "tool_calls": happened.get("tool_calls", [])}
            problem = reply.get("error") or (f"http {status}" if status != 200 else None)
            verdict = judge(turn, as_run(answer), expected, RuntimeError(problem) if problem else None)
            rows.append({
                "case": turn["id"], "lang": talk["lang"], "question": turn["question"], "asked_at": asked_at,
                "release": release, "http": status, "seconds": round(seconds, 3), "trace_id": reply.get("trace_id"),
                **answer, "neurons": happened.get("neurons"), "error": problem,
                "expected": {"zone": turn["expected_zone"], "prayer": turn["prayer"], "date": expected.day.isoformat(),
                             "time": expected.time, "read_from": spec()["truth_periods"]},
                "correct": verdict.correct, "failure": verdict.failure})
    return rows


def whole(row: dict[str, Any]) -> bool:
    """Sentry files spans one by one: an answer is kept once its request and each of its tool calls are there."""
    ops = [span["op"] for span in row["spans"]]
    return "http.server" in ops and ops.count("gen_ai.execute_tool") == len(row["tool_calls"])


def keep(name: str, content: Any) -> Path:
    """Writes one evidence file; a file already there is never changed."""
    folder = ROOT / spec()["results_dir"]
    folder.mkdir(parents=True, exist_ok=True)
    with (folder / f"{name}.json").open("x", encoding="utf-8") as out:
        out.write(json.dumps(content, ensure_ascii=False, indent=1) + "\n")
    return folder / f"{name}.json"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--before", action="store_true", help="read the failed runs back from Sentry and keep them")
    mode.add_argument("--ask", action="store_true", help="ask the live demo and write a raw file")
    mode.add_argument("--keep", type=Path, help="a raw file: add the spans Sentry has for each answer and keep it")
    args = parser.parse_args(argv)
    if args.ask:
        live = canary_spec()
        with tempfile.TemporaryDirectory() as folder, httpx.Client(
                base_url=live["site"], timeout=live["timeout_seconds"], headers={"User-Agent": live["user_agent"]}) as client:
            rows = ask(Site(client), JakimClient(Cache(Path(folder) / "jakim.sqlite")))
        out = path("raw_dir") / f"{spec()['raw_prefix']}{datetime.now(UTC):%Y%m%d%H%M}.json"
        out.write_text(json.dumps(rows, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        for row in rows:
            print(row["case"], row["http"], row["failure"], row["expected"]["time"], row["trace_id"], row["answer"])
        print(out.relative_to(ROOT))
        return 0 if all(row["correct"] for row in rows) else 1
    with httpx.Client(headers={"Authorization": f"Bearer {os.environ['SENTRY_AUTH_TOKEN']}"}, timeout=30) as client:
        if args.before:
            print(keep("before", before(client)).relative_to(ROOT))
            return 0
        rows = [{**row, "spans": spans(client, row["trace_id"])} for row in json.loads(args.keep.read_text(encoding="utf-8"))]
    if missing := [row["trace_id"] for row in rows if not whole(row)]:
        print(f"Sentry does not have every span yet for {missing}", file=sys.stderr)
        return 1
    print(keep(args.keep.stem.removeprefix("incident-"), rows).relative_to(ROOT))
    return 0


if __name__ == "__main__":
    sys.exit(main())
