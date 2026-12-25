"""Builds one agent version from agent/config/agent.json and asks it a question."""

import time
from datetime import datetime

from pydantic_ai import Agent
from pydantic_ai.models import Model

from . import asking, grounding, language, scope
from .budget import Budget
from .conversations import Conversation
from .jakim import JakimClient
from .models import MeteredModel, model_settings, workers_ai
from .observability import annotate
from .run import Run
from .settings import config, prompt
from .tools import TOOLS, Deps
from .zones import zone_table

# Output checks per version, in this order: version 3 refuses an answer whose times JAKIM did not give (grounding.py);
# version 3.1 also one that no tool stands behind (scope.py), and sends back one in the wrong language (language.py);
# version 3.2 puts its fixed question back in place of the model's (asking.py).
VALIDATORS = {
    "v3": [grounding.check],
    "v3.1": [grounding.check, scope.check, language.check],
    "v3.2": [grounding.check, asking.check, language.check],
}


def prayer_names() -> str:
    """"fajr (Subuh / Fajr), …": the keys version 3's tool answers with, and what users call them."""
    prayers = config("jakim")["prayers"]
    return ", ".join(f"{key} ({names['ms']} / {names['en']})" for key, names in prayers.items())


def instructions(version: str, now: datetime, lang: str | None = None) -> str:
    """The version's prompt with its placeholders filled in: today in Malaysia, and for some versions the zone
    table (version 2), the prayer keys (version 3) or the language to answer in (version 3.1)."""
    text = prompt(config("agent")["versions"][version]["prompt"])
    fill = {
        "{today}": lambda: f"{now:%A, %-d %B %Y}",
        "{today_iso}": lambda: now.date().isoformat(),
        "{zones}": zone_table,
        "{prayers}": prayer_names,
        "{language}": lambda: language.instruction(lang),
    }
    for name, value in fill.items():
        if name in text:
            text = text.replace(name, value())
    return text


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
            name=f"masuk-waktu-{version}",
            deps_type=Deps,
            tools=TOOLS[version],
            model_settings=model_settings(),
            retries=config("agent")["retries"],
        )
        for validator in VALIDATORS.get(version, []):
            self.agent.output_validator(validator)

    async def ask(
        self, question: str, run: Run | None = None, conversation: Conversation | None = None, page_lang: str | None = None,
    ) -> Run:
        """Answers one question. Pass your own `run` to keep the record when this raises. With a `conversation` the
        model sees its earlier turns and may reuse the zones found in them; a failed turn is not added to it. `page_lang` is the
        language of the page, used when neither the question nor the conversation shows one."""
        run = run or Run()
        run.language = language.detect(question) or (conversation.language if conversation else None) or page_lang
        started = time.monotonic()
        try:
            said = (*(conversation.questions() if conversation else ()), question)
            result = await self.agent.run(
                question,
                deps=Deps(run, self.jakim, conversation.resolved if conversation else set(), language=run.language, said=said),
                model=MeteredModel(self.model, self.alias, self.budget, run),
                instructions=instructions(self.version, self.jakim.now(), run.language),
                message_history=conversation.history() if conversation else None,
            )
            run.answer = result.output
            if conversation is not None:
                conversation.add(result.new_messages(), time.monotonic())
                conversation.language = run.language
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
