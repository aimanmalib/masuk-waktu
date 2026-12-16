"""H1: reads traces back from the Sentry API and checks each has the spans and token fields the challenge asks for.

    uv run --project agent python scripts/sentry_spans.py eval/results/v1-70b-202612161010.jsonl --sample 5

For each trace: invoke_agent, chat and execute_tool spans present; every chat span carries input tokens, output
tokens and the model; and there is exactly one chat span per model call the run counted (no duplicates).
Needs SENTRY_ORG and SENTRY_AUTH_TOKEN. Reads only.
"""

import argparse
import json
import os
import sys
from collections import Counter
from pathlib import Path
from typing import Any

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "agent"))
from masuk_waktu.settings import config  # noqa: E402


def spans(client: httpx.Client, trace_id: str) -> list[dict[str, Any]]:
    api = config("sentry")["api"]
    fields = ["span.op", "span.description", "span.status", *api["chat_fields"]]
    response = client.get(
        f"{api['base_url']}/organizations/{os.environ['SENTRY_ORG']}/events/",
        params=[("dataset", "spans"), ("query", f"trace:{trace_id}"), ("statsPeriod", api["stats_period"]),
                ("per_page", "100"), *[("field", name) for name in fields]],
    )
    response.raise_for_status()
    return response.json()["data"]


def check(found: list[dict[str, Any]], model_calls: int) -> list[str]:
    """What is missing from one trace; empty when it passes."""
    api = config("sentry")["api"]
    ops = Counter(span["span.op"] for span in found)
    problems = [f"no {op} span" for op in api["required_ops"] if not ops[op]]
    chats = [span for span in found if span["span.op"] == "gen_ai.chat"]
    problems += [f"chat span without {name}" for name in api["chat_fields"] if any(span.get(name) is None for span in chats)]
    if len(chats) != model_calls:
        problems.append(f"{len(chats)} chat spans for {model_calls} model calls")
    return problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("results", type=Path, help="a result file (.jsonl) whose trace ids to check")
    parser.add_argument("--sample", type=int, default=5, help="how many traces, spread over the file")
    args = parser.parse_args(argv)
    rows = [json.loads(line) for line in args.results.read_text(encoding="utf-8").splitlines() if line.strip()]
    step = max(1, len(rows) // args.sample)
    picked = rows[::step][: args.sample]
    failed = 0
    headers = {"Authorization": f"Bearer {os.environ['SENTRY_AUTH_TOKEN']}"}
    with httpx.Client(headers=headers, timeout=30) as client:
        for row in picked:
            found = spans(client, row["trace_id"])
            problems = check(found, row["model_calls"])
            failed += bool(problems)
            ops = dict(sorted(Counter(span["span.op"] for span in found).items()))
            print(json.dumps({"case": row["case"], "trace_id": row["trace_id"], "model_calls": row["model_calls"],
                              "spans": ops, "pass": not problems, "problems": problems}))
    print(f"H1: {len(picked) - failed} of {len(picked)} traces pass")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
