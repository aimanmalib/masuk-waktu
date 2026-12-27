"""The off-script questions asked to a version that was never the live demo (version 2), straight to the agent.

    uv run --project agent python -m eval.offscript_direct --ask v2    # ask what has no row yet today
    uv run --project agent python -m eval.offscript --promote          # then keep the finished run, as for the live demo

Same questions, same judge and same rows as eval/offscript.py. What differs: no public site and no rate limit in between,
the Sentry environment is `eval`, and what it may use in a day is `empty_tool` in eval/eval.json, which leaves a reserve
for the demo. The versions that may be asked this way are `asked_directly` in eval/offscript.json.
"""

import argparse
import asyncio
import sys
import time
from typing import Any

import sentry_sdk
from sentry_sdk.ai import set_conversation_id

from masuk_waktu import observability
from masuk_waktu.agent import PrayerAgent
from masuk_waktu.budget import Budget, BudgetExceeded
from masuk_waktu.conversations import Conversations
from masuk_waktu.jakim import JakimClient
from masuk_waktu.run import Run

from . import offscript
from .empty_tool import allowance
from .run import read_rows
from .settings import path, settings

SET = "offscript"


class Direct:
    """Stands in for `Site` in eval/offscript.py: one agent version in this process, answering in the site's format."""

    def __init__(self, version: str, budget: Budget, jakim: JakimClient | None = None, model: Any = None):
        observability.init(settings()["environment"], version)  # before the agent is built, or it has no tool spans
        self.version, self.agent = version, PrayerAgent(version, budget, None, jakim, model)
        self.conversations, self.sleep = Conversations(), time.sleep

    def live(self) -> tuple[str, str, str]:
        return self.version, self.agent.alias, observability.release(self.version)

    def wait_turn(self) -> None:
        """No rate limit here; JAKIM's own is kept by its client."""

    def ask(self, question: str, page_lang: str, conversation: str) -> tuple[int, dict[str, Any], float]:
        return asyncio.run(self.answer(question, page_lang, conversation))

    async def answer(self, question: str, page_lang: str, conversation: str) -> tuple[int, dict[str, Any], float]:
        run, status, error, started = Run(), 200, None, time.monotonic()
        with observability.traced_run(self.version, self.agent.alias, {"eval.set": SET}) as trace:
            set_conversation_id(conversation)
            try:
                await self.agent.ask(question, run, self.conversations.get(conversation), page_lang)
            except BudgetExceeded:
                status, error = 503, "budget"
            except Exception as failure:  # the agent's own failure is a result here
                sentry_sdk.capture_exception(failure)
                status, error = 502, type(failure).__name__
            reply = {"answer": run.answer, "trace_id": trace.id, "error": error, "happened": {
                "neurons": round(run.neurons, 3),
                "tool_calls": [{"name": call.name, "arguments": call.arguments, "status": call.status, "error": call.error}
                               for call in run.tool_calls]}}
        return status, reply, time.monotonic() - started


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--ask", choices=offscript.spec()["asked_directly"], required=True, help="the agent version to ask")
    version, budget = parser.parse_args(argv).ask, allowance()
    print(f"Neurons it may use today: {budget.cap:.0f}, used {budget.spent():.0f}", file=sys.stderr)
    file, finished = offscript.ask_all(Direct(version, budget), JakimClient(), path("raw_dir"))
    sentry_sdk.flush()
    rows = read_rows(file)
    print(f"{file.name}: {sum(row['correct'] for row in rows)} of {len(rows)} right{'' if finished else ' (not finished)'}")
    return 0 if finished else 1


if __name__ == "__main__":
    sys.exit(main())
