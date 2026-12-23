"""The agent's HTTP service: `POST /ask` and `GET /healthz`. Only the web server calls it, never the browser.

    uvicorn --factory masuk_waktu.api:create_app
"""

import os
import uuid
from typing import Any, Literal

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sentry_sdk.ai import set_conversation_id

from . import observability
from .agent import PrayerAgent
from .budget import Budget, BudgetExceeded
from .canary import Tickets
from .conversations import Conversations
from .run import Run, ToolCall
from .scope import AnsweredWithoutTool, refusal
from .settings import config
from .zones import zones


class Question(BaseModel):
    question: str = Field(min_length=1, max_length=config("limits")["max_question_chars"])
    conversation_id: str | None = Field(default=None, pattern=r"^[A-Za-z0-9_-]{8,64}$")
    lang: Literal["ms", "en"] | None = None


def card(run: Run) -> dict[str, Any] | None:
    """The answer card. Its times are JAKIM's row, never the model's words."""
    if run.zone is None or run.day is None:
        return None
    zone = zones()[run.zone]
    return {
        "zone": run.zone,
        "zone_name": zone["text"],
        "state": zone["state"],
        "date": run.day.day.isoformat(),
        "hijri": run.day.hijri,
        "times": {key: f"{time:%H:%M}" for key, time in run.day.times.items()},
    }


def happened(run: Run) -> dict[str, Any]:
    """The "What happened" panel: the numbers this run sent to Sentry."""
    return {
        "steps": [{"kind": "tool" if isinstance(step, ToolCall) else "model"} | vars(step) for step in run.steps],
        "tool_calls": [vars(call) for call in run.tool_calls],
        "model_calls": run.model_calls,
        "input_tokens": run.input_tokens,
        "output_tokens": run.output_tokens,
        "neurons": round(run.neurons, 3),
        "latency_ms": run.latency_ms,
    }


def create_app(agent: PrayerAgent | None = None) -> FastAPI:
    if agent is None:
        environment, demo = os.environ.get("MASUK_WAKTU_ENV", "dev"), config("agent")["demo"]
        observability.init(environment, demo["version"])
        agent = PrayerAgent(demo["version"], Budget(environment), alias=demo["model"])
    # The same agent under the canary's own cap, for questions that carry a ticket (canary.py).
    tickets, canary_environment = Tickets(agent.budget.path), config("canary")["environment"]
    canary = PrayerAgent(agent.version, Budget(canary_environment, agent.budget.path), agent.alias, agent.jakim, agent.model)
    conversations = Conversations()
    app = FastAPI(title="Masuk Waktu agent", docs_url=None, redoc_url=None, openapi_url=None)

    @app.get("/healthz")
    async def healthz() -> dict[str, Any]:
        return {"ok": True, "release": observability.release(agent.version), "model": agent.alias}

    @app.post("/ask")
    async def ask(body: Question) -> JSONResponse:
        conversation, run = body.conversation_id or uuid.uuid4().hex, Run()
        reply: dict[str, Any] = {"conversation_id": conversation}
        ticket = tickets.take(body.conversation_id)
        answering = canary if ticket else agent
        if ticket:
            observability.in_environment(canary_environment)
        try:
            answering.budget.check()
            with observability.traced_run(agent.version, agent.alias, {"ui.lang": body.lang}, joins=ticket) as trace:
                reply["trace_id"] = trace.id
                set_conversation_id(conversation)
                await answering.ask(body.question, run, conversations.get(conversation), body.lang)
        except BudgetExceeded:
            return JSONResponse(reply | {"error": "budget"}, 503)
        except AnsweredWithoutTool:  # an issue in Sentry; the visitor gets the fixed sentence, not the model's words
            return JSONResponse(reply | {"answer": refusal(run.language), "refused": True, "card": None, "happened": happened(run)})
        except Exception:  # traced_run has sent it to Sentry; the visitor gets a reason code and the trace id
            return JSONResponse(reply | {"error": "failed", "happened": happened(run)}, 502)
        return JSONResponse(reply | {"answer": run.answer, "card": card(run), "happened": happened(run)})

    return app
