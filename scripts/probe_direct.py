"""H0: ask four open models about prayer times straight from Workers AI, before the agent is built.

    uv run --project agent --env-file <keys> python scripts/probe_direct.py    # calls the models, writes eval/probe/
    uv run --project agent python scripts/probe_direct.py --report             # rewrites H0 in docs/MEASUREMENTS.md

Three measurements: prompt tokens of a 12-word question without tools, whether a tool call comes back (and which zone it
names), and the zone code one model gives for each golden-set city. Questions live in eval/probe_spec.json. Every call is
counted in the Neuron ledger first. The report (scripts/probe_report.py) is made from the saved file, never typed.
"""

import json
import os
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx

from masuk_waktu.budget import Budget, BudgetExceeded
from masuk_waktu.jakim import JakimClient, JakimError
from masuk_waktu.settings import config

ROOT = Path(__file__).resolve().parents[1]
SPEC = ROOT / "eval" / "probe_spec.json"
GOLDEN = ROOT / "eval" / "golden.json"
OUT_DIR = ROOT / "eval" / "probe"


class QuotaReached(Exception):
    """Cloudflare says the free allocation is used up."""


class Prober:
    def __init__(self, http: httpx.Client, budget: Budget, jakim: JakimClient, spec: dict[str, Any]):
        self.http, self.budget, self.jakim, self.spec = http, budget, jakim, spec

    def chat(self, alias: str, question: str, **extra: Any) -> dict[str, Any]:
        """One request. The row holds what the model sent back and what it cost, or the error."""
        self.budget.check()
        agent = config("agent")
        body = {
            "model": config("models")["models"][alias]["id"],
            "messages": [{"role": "user", "content": question}],
            "temperature": agent["temperature"],
            "max_tokens": agent["max_tokens"],
        } | extra
        row: dict[str, Any] = {"model": alias, "question": question}
        started = time.monotonic()
        try:
            response = self.http.post("chat/completions", json=body)
        except httpx.HTTPError as error:
            return row | {"error": type(error).__name__}
        row["latency_ms"] = round((time.monotonic() - started) * 1000)
        if response.status_code == 429:
            raise QuotaReached(response.text[:300])
        if response.status_code != 200:
            return row | {"error": f"HTTP {response.status_code}", "detail": response.text[:300]}
        answer = response.json()
        usage, message = answer["usage"], answer["choices"][0]["message"]
        tokens = usage["prompt_tokens"], usage["completion_tokens"]
        row |= {"prompt_tokens": tokens[0], "completion_tokens": tokens[1]}
        row["neurons"] = round(self.budget.record(alias, *tokens), 3)
        calls = [call["function"] for call in message.get("tool_calls") or []]
        return row | {"content": message.get("content"), "tool_calls": calls}

    def plain(self, alias: str) -> dict[str, Any]:
        return {"kind": "plain"} | self.chat(alias, self.spec["plain_question"])

    def tool(self, alias: str, case: dict[str, Any]) -> dict[str, Any]:
        row = self.chat(alias, case["question"], tools=[self.spec["tool"]])
        row |= {"kind": "tool", "case": case["id"], "expected_zone": case["expected_zone"], "prayer": case["prayer"]}
        if row.get("tool_calls"):
            arguments = row["tool_calls"][0]["arguments"]
            try:
                arguments = json.loads(arguments) if isinstance(arguments, str) else arguments
                row |= {"zone": str(arguments["zone"]), "period": str(arguments.get("period"))}
            except (ValueError, KeyError, TypeError):
                row["error"] = "unreadable tool arguments"
        if "zone" in row:
            row["jakim"] = self.compare(case, row["zone"])
        return row

    def compare(self, case: dict[str, Any], zone: str) -> dict[str, Any]:
        """What JAKIM says today for the zone the model chose and for the right one."""
        found: dict[str, Any] = {}
        try:
            for key, code in (("chosen", zone), ("expected", case["expected_zone"])):
                answer = self.jakim.fetch(code, "today")
                time_of = answer.days[0].times[case["prayer"]].strftime("%H:%M") if answer.days else None
                found[key] = {"zone": code, "status": answer.status, "time": time_of}
        except JakimError as error:
            found["error"] = str(error)[:200]
        return found

    def zone(self, wording: str, place: str, expected: str) -> dict[str, Any]:
        question = self.spec["zone_prompts"][wording].format(place=place)
        row = self.chat(self.spec["zone_model"], question, max_tokens=self.spec["zone_max_tokens"])
        return {"kind": "zone", "wording": wording, "place": place, "expected_zone": expected} | row


def run(prober: Prober, golden: dict[str, Any], write) -> None:
    cases = {case["id"]: case for case in golden["cases"]}
    for alias in config("models")["models"]:
        write(prober.plain(alias))
        for case_id in prober.spec["tool_cases"]:
            write(prober.tool(alias, cases[case_id]))
    places = {case["place"]: case["expected_zone"] for case in golden["cases"]}
    for wording in prober.spec["zone_prompts"]:
        for place, expected in places.items():
            write(prober.zone(wording, place, expected))


def main() -> int:
    spec, golden = (json.loads(path.read_text(encoding="utf-8")) for path in (SPEC, GOLDEN))
    http = httpx.Client(
        base_url=config("models")["base_url"].format(CF_ACCOUNT_ID=os.environ["CF_ACCOUNT_ID"]),
        headers={"Authorization": f"Bearer {os.environ['CF_API_TOKEN']}"},
        timeout=120,
    )
    prober = Prober(http, Budget(spec["environment"]), JakimClient(), spec)
    OUT_DIR.mkdir(exist_ok=True)
    path = OUT_DIR / f"h0-{datetime.now(UTC):%Y%m%d%H%M}.jsonl"
    with path.open("x", encoding="utf-8") as out:
        def write(row: dict[str, Any]) -> None:
            row = {"at": datetime.now(UTC).isoformat(timespec="seconds")} | row
            out.write(json.dumps(row, ensure_ascii=False) + "\n")
            out.flush()
        try:
            run(prober, golden, write)
        except (BudgetExceeded, QuotaReached) as stop:
            print(f"stopped early: {stop}", file=sys.stderr)
            return 1
    print(f"{path.relative_to(ROOT)}: {prober.budget.spent():.1f} of {prober.budget.cap:.0f} Neurons used today")
    return 0


if __name__ == "__main__":
    if "--report" in sys.argv[1:]:
        import probe_report

        sys.exit(probe_report.main())
    sys.exit(main())
