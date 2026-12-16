"""Runs the golden set through agent versions, one result file per queue item, and resumes where it stopped.

    uv run --project agent python -m eval.run              # work down eval/queue.json
    uv run --project agent python -m eval.run --promote    # copy finished runs from eval/raw to eval/results

A queue item's `set` is "golden", "special" or "conversations" (H6: eval/conversations.json, every turn judged).

Runs are written to eval/raw (not tracked) one line per case as soon as it is judged, so a stopped run loses nothing.
A used-up Neuron day (our cap or Cloudflare's) or an unreadable JAKIM stops the queue; the next start carries on.
Finished runs are copied to eval/results, which only ever grows, and committed from there.
"""

import argparse
import asyncio
import json
import os
import shutil
import sys
import time
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import sentry_sdk
from pydantic_ai.models import Model
from sentry_sdk.ai import set_conversation_id

from masuk_waktu import observability
from masuk_waktu.agent import PrayerAgent
from masuk_waktu.budget import Budget, BudgetExceeded
from masuk_waktu.conversations import Conversation
from masuk_waktu.jakim import JakimClient, JakimError
from masuk_waktu.run import Run

from .judge import judge, truth
from .settings import path, settings

DONE, PAUSED, NOT_BUILT, DROPPED = "done", "paused", "not built", "dropped"


def cases(name: str) -> list[dict[str, Any]]:
    """`cases("golden")` is the 52 main cases; `cases("special")` the six reported apart."""
    golden = json.loads(path("golden").read_text(encoding="utf-8"))
    return golden["cases" if name == "golden" else name]


def units(name: str) -> list[tuple[str | None, list[dict[str, Any]]]]:
    """What is asked together: each golden or special case alone, or the turns of one scripted conversation. A turn
    is a case like any other; its place and expected zone come from the golden case the conversation names."""
    if name != "conversations":
        return [(None, [case]) for case in cases(name)]
    golden = {case["id"]: case for case in cases("golden")}
    talks = json.loads(path("conversations").read_text(encoding="utf-8"))["conversations"]
    return [
        (talk["id"], [
            turn | {"id": f"{talk['id']}-t{number}", "lang": talk["lang"], "place": golden[talk["place_case"]]["place"],
                    "expected_zone": golden[talk["place_case"]]["expected_zone"]}
            for number, turn in enumerate(talk["turns"], 1)
        ])
        for talk in talks
    ]


def key(item: dict[str, Any]) -> str:
    return f"{item['version']}-{item['alias']}-{item['set']}-r{item['repeat']}"


def read_rows(file: Path) -> list[dict[str, Any]]:
    if not file.exists():
        return []
    return [json.loads(line) for line in file.read_text(encoding="utf-8").splitlines() if line.strip()]


def write_json(file: Path, value: Any) -> None:
    temporary = file.with_name(f".{file.name}.{os.getpid()}.tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(temporary, file)


class Evaluator:
    """Works down the queue. Budget, JAKIM, models and Sentry options can be replaced in tests."""

    def __init__(
        self,
        raw_dir: Path | None = None,
        budget: Budget | None = None,
        jakim: JakimClient | None = None,
        model_for: Callable[[str], Model | None] = lambda alias: None,
        sentry: dict[str, Any] | None = None,
        clock: Callable[[], float] = time.time,
    ):
        self.raw = raw_dir or path("raw_dir")
        self.raw.mkdir(parents=True, exist_ok=True)
        self.budget = budget or Budget(settings()["environment"])
        self.jakim = jakim or JakimClient()
        self.model_for, self.sentry, self.clock = model_for, sentry or {}, clock
        self.state_file = self.raw / "state.json"
        self.state = json.loads(self.state_file.read_text(encoding="utf-8")) if self.state_file.exists() else {}
        self.state.setdefault("items", {})

    def save(self) -> None:
        write_json(self.state_file, self.state)

    def stem(self, item: dict[str, Any]) -> str:
        """`<version>-<alias>-<YYYYMMDDHHMM>` (UTC), moved on a minute if that name is taken."""
        at = datetime.fromtimestamp(self.clock(), UTC)
        taken = {entry["file"] for entry in self.state["items"].values()}
        while (name := f"{item['version']}-{item['alias']}-{at:%Y%m%d%H%M}") in taken:
            at += timedelta(minutes=1)
        return name

    async def queue(self, items: list[dict[str, Any]]) -> str:
        """Runs every item not yet done. Returns PAUSED when the day's Neurons or JAKIM stopped it, else DONE."""
        for item in items:
            entry = self.state["items"].get(key(item), {})
            if entry.get("status") in (DONE, DROPPED):
                continue
            if item.get("drop_if_cut") and self.state.get("cut", {}).get("cut"):
                self.state["items"][key(item)] = {"file": None, "status": DROPPED}
                self.save()
                continue
            status = await self.item(item)
            print(f"{key(item)}: {status}", file=sys.stderr)
            if status == PAUSED:
                return PAUSED
        return DONE

    async def item(self, item: dict[str, Any]) -> str:
        # Sentry first: its Pydantic AI integration adds the invoke_agent and execute_tool hooks when an Agent is built.
        observability.init(settings()["environment"], item["version"], **self.sentry)
        try:
            agent = PrayerAgent(item["version"], self.budget, item["alias"], self.jakim, self.model_for(item["alias"]))
        except ValueError:
            return NOT_BUILT
        entry = self.state["items"].setdefault(key(item), {"file": self.stem(item), "status": PAUSED})
        self.save()
        file = self.raw / f"{entry['file']}.jsonl"
        seen = {row["case"] for row in read_rows(file)}
        try:
            for talk, unit in units(item["set"]):
                if all(case["id"] in seen for case in unit):
                    continue
                # A conversation stopped halfway is asked again from its first turn, so its rows are written together.
                conversation = (f"{entry['file']}-{talk}", Conversation()) if talk else None
                try:
                    found = [await self.case(agent, item, entry["file"], case, conversation) for case in unit]
                except (BudgetExceeded, JakimError) as stop:
                    print(f"stopped, carry on later: {stop}", file=sys.stderr)
                    return PAUSED
                with file.open("a", encoding="utf-8") as out:
                    out.writelines(json.dumps(row, ensure_ascii=False) + "\n" for row in found)
                self.cut_rule(item, file)
            entry["status"] = DONE
            self.save()
            return DONE
        finally:
            sentry_sdk.flush()

    async def case(
        self, agent: PrayerAgent, item: dict[str, Any], stem: str, case: dict[str, Any],
        conversation: tuple[str, Conversation] | None = None,
    ) -> dict[str, Any]:
        """Asks one question and judges it. JAKIM's truth is read first, so a JAKIM outage costs no Neurons.
        `conversation` (its id and what it remembers) makes the question a turn of that conversation."""
        today = self.jakim.now().date()
        right = None
        if case.get("expect", "answer") == "answer":
            right = truth(case, self.jakim.fetch(case["expected_zone"], settings()["truth_period"]), today)
        run, error = Run(), None
        asked_at = datetime.fromtimestamp(self.clock(), UTC).isoformat(timespec="seconds")
        tags = {"eval.case": case["id"], "eval.lang": case["lang"], "expected.zone": case.get("expected_zone"),
                "eval.conversation": conversation[0] if conversation else None}
        with observability.traced_run(item["version"], agent.alias, tags) as trace:
            if conversation:
                set_conversation_id(conversation[0])
            try:
                await agent.ask(case["question"], run, conversation[1] if conversation else None)
            except BudgetExceeded:
                raise
            except Exception as failure:  # any other failure is the agent's, and is scored
                error = failure
                sentry_sdk.capture_exception(failure)
            verdict = judge(case, run, right, error)
            trace.score(verdict.correct, verdict.failure)
            trace_id = trace.id
        expected = {"expect": case.get("expect", "answer"), "zone": case.get("expected_zone"), "prayer": case["prayer"]}
        if right:
            expected |= {"date": right.day.isoformat(), "time": right.time}
        return ({"conversation": conversation[0]} if conversation else {}) | {
            "run": stem, "case": case["id"], "set": item["set"], "version": item["version"], "alias": agent.alias,
            "repeat": item["repeat"], "lang": case["lang"], "question": case["question"], "asked_at": asked_at,
            "trace_id": trace_id, "answer": run.answer,
            "tool_calls": [
                {"name": call.name, "arguments": call.arguments, "status": call.status, "bytes": call.payload_bytes}
                for call in run.tool_calls
            ],
            "expected": expected, "correct": verdict.correct, "failure": verdict.failure,
            "error": None if error is None else f"{type(error).__name__}: {error}"[:300],
            "input_tokens": run.input_tokens, "output_tokens": run.output_tokens, "neurons": round(run.neurons, 3),
            "model_calls": run.model_calls, "latency_ms": run.latency_ms,
        }

    def cut_rule(self, item: dict[str, Any], file: Path) -> None:
        """PRD 4.5, worked out once, by the machine, after the sample cases of the first repeat of the named run."""
        rule = settings()["cut_rule"]
        if "cut" in self.state or item["repeat"] != 1:
            return
        if any(item[name] != rule[name] for name in ("version", "alias", "set")):
            return
        rows = read_rows(file)
        if len(rows) < rule["sample"]:
            return
        sample = rows[: rule["sample"]]
        mean = sum(row["neurons"] for row in sample) / len(sample)
        left_cases = len(cases(rule["set"])) * rule["from_repeats"] - len(sample)
        left_budget = rule["days"] * self.budget.cap - self.budget.spent()
        self.state["cut"] = {
            "run": file.stem, "sample": len(sample), "mean_neurons": round(mean, 3), "cases_left": left_cases,
            "needed": round(mean * left_cases, 1), "budget_left": round(left_budget, 1), "days": rule["days"],
            "cap_per_day": self.budget.cap, "cut": mean * left_cases > left_budget,
            "repeats": rule["to_repeats"] if mean * left_cases > left_budget else rule["from_repeats"],
        }
        self.save()


def promote(raw_dir: Path | None = None, results_dir: Path | None = None) -> list[Path]:
    """Copies each finished run, and the cut-rule record, into eval/results. Never changes a file already there."""
    raw, results = raw_dir or path("raw_dir"), results_dir or path("results_dir")
    state_file = raw / "state.json"
    state = json.loads(state_file.read_text(encoding="utf-8")) if state_file.exists() else {"items": {}}
    wanted = [(raw / f"{entry['file']}.jsonl", results / f"{entry['file']}.jsonl")
              for entry in state["items"].values() if entry.get("status") == DONE]
    copied = []
    results.mkdir(parents=True, exist_ok=True)
    if "cut" in state:
        record = raw / "cut-rule.json"
        write_json(record, state["cut"])
        wanted.append((record, results / "cut-rule.json"))
    for source, target in wanted:
        if target.exists():
            if target.read_bytes() != source.read_bytes():
                raise SystemExit(f"{target} already exists with other content; results are never rewritten")
            continue
        shutil.copyfile(source, target)
        copied.append(target)
    return copied


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--queue", type=Path, default=path("queue"), help="queue file (default eval/queue.json)")
    parser.add_argument("--promote", action="store_true", help="copy finished runs to eval/results and stop")
    args = parser.parse_args(argv)
    if args.promote:
        for file in promote():
            print(file.relative_to(path("results_dir").parent.parent))
        return 0
    items = json.loads(args.queue.read_text(encoding="utf-8"))["items"]
    status = asyncio.run(Evaluator().queue(items))
    print(f"queue: {status}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
