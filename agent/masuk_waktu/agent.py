"""Builds one agent version from agent/config/agent.json and asks it a question."""

import time
from datetime import datetime

from pydantic_ai import Agent
from pydantic_ai.models import Model

from .budget import Budget
from .jakim import JakimClient
from .models import MeteredModel, model_settings, workers_ai
from .observability import annotate
from .run import Run
from .settings import config, prompt
from .tools import TOOLS, Deps


def instructions(version: str, now: datetime) -> str:
    """The version's prompt with today's date in Malaysia filled in."""
    return prompt(config("agent")["versions"][version]["prompt"]).replace("{today}", f"{now:%A, %-d %B %Y}")


class PrayerAgent:
    """One version on one model. `model` replaces Workers AI in tests."""

    def __init__(
        self,
        version: str,
        budget: Budget,
        alias: str | None = None,
        jakim: JakimClient | None = None,
        model: Model | None = None,
    ):
        if version not in TOOLS:
            raise ValueError(f"agent version {version!r} has no tools; built so far: {sorted(TOOLS)}")
        self.version, self.budget = version, budget
        self.alias = alias or config("agent")["versions"][version]["model"]
        self.jakim = jakim or JakimClient()
        self.model = model or workers_ai(self.alias)
        self.agent = Agent(
            name=f"masuk-waktu-{version}", deps_type=Deps, tools=TOOLS[version], model_settings=model_settings()
        )

    async def ask(self, question: str, run: Run | None = None) -> Run:
        """Answers one question. Pass your own `run` to keep the record when this raises."""
        run = run or Run()
        started = time.monotonic()
        try:
            result = await self.agent.run(
                question,
                deps=Deps(run, self.jakim),
                model=MeteredModel(self.model, self.alias, self.budget, run),
                instructions=instructions(self.version, self.jakim.now()),
            )
            run.answer = result.output
        finally:
            run.latency_ms = round((time.monotonic() - started) * 1000)
            annotate({
                "run.model_calls": run.model_calls,
                "run.tool_calls": len(run.tool_calls),
                "run.input_tokens": run.input_tokens,
                "run.output_tokens": run.output_tokens,
                "run.neurons": round(run.neurons, 3),
            })
        return run
