"""Workers AI as a Pydantic AI model, with the Neuron guard around every request."""

import os
import time
from typing import Any

import httpx2
from pydantic_ai.exceptions import ModelHTTPError
from pydantic_ai.messages import ModelMessage, ModelMessagesTypeAdapter, ModelResponse, TextPart
from pydantic_ai.models import Model, ModelRequestParameters
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.models.wrapper import WrapperModel
from pydantic_ai.profiles.openai import OpenAIModelProfile
from pydantic_ai.providers.openai import OpenAIProvider
from pydantic_ai.settings import ModelSettings

from .budget import Budget, QuotaReached, is_quota_error, neurons
from .run import Run
from .settings import config


class WorkersAIProvider(OpenAIProvider):
    """Cloudflare's OpenAI-compatible address, under its own name in the traces."""

    @property
    def name(self) -> str:
        return config("models")["provider"]


class WorkersAIChatModel(OpenAIChatModel):
    """OpenAI Chat Completions, with the one difference Workers AI insists on.

    Pydantic AI sends a tool-calling assistant turn with `content: null`, as OpenAI allows. Workers AI answers that
    second request with HTTP 400 (code 5006, "Type mismatch of '/messages/2/content', 'string' not in 'null'"),
    so every answer that used a tool would fail. An empty string is accepted and means the same.
    """

    async def _map_messages(self, *args: Any, **kwargs: Any) -> list[Any]:
        messages = await super()._map_messages(*args, **kwargs)
        for message in messages:
            if message.get("role") == "assistant" and message.get("content") is None:
                message["content"] = ""
        return messages


def workers_ai(alias: str, http_client: httpx2.AsyncClient | None = None) -> WorkersAIChatModel:
    """`workers_ai("70b")`. Account and token come from CF_ACCOUNT_ID and CF_API_TOKEN."""
    models = config("models")
    provider = WorkersAIProvider(
        base_url=models["base_url"].format(CF_ACCOUNT_ID=os.environ["CF_ACCOUNT_ID"]),
        api_key=os.environ["CF_API_TOKEN"],
        http_client=http_client,
    )
    # Workers AI reads `max_tokens`; the OpenAI default here would send `max_completion_tokens` and lose the limit.
    profile = OpenAIModelProfile(
        openai_chat_supports_max_completion_tokens=False, openai_supports_strict_tool_definition=False
    )
    return WorkersAIChatModel(models["models"][alias]["id"], provider=provider, profile=profile)


def model_settings() -> ModelSettings:
    agent, models = config("agent"), config("models")
    return ModelSettings(
        temperature=agent["temperature"],
        max_tokens=agent["max_tokens"],
        timeout=models["timeout_seconds"],
        max_retries=models["max_retries"],
    )


class MeteredModel(WrapperModel):
    """Refuses a request that would pass the day's cap, then writes what each answer cost to the ledger and the run. Once a
    tool has set the run's question back, the model is not asked again: that sentence is the reply."""

    def __init__(self, wrapped: Model, alias: str, budget: Budget, run: Run):
        super().__init__(wrapped)
        self.alias, self.budget, self.run = alias, budget, run

    def estimate(self, messages: list[ModelMessage]) -> float:
        """Neurons this request may cost: the text so far, plus a full-length answer."""
        characters = len(ModelMessagesTypeAdapter.dump_json(messages))
        return neurons(self.alias, characters // config("limits")["chars_per_token"], config("agent")["max_tokens"])

    async def request(
        self,
        messages: list[ModelMessage],
        model_settings: ModelSettings | None,
        model_request_parameters: ModelRequestParameters,
    ) -> ModelResponse:
        if self.run.ask_back is not None:  # a tool has ended the run with a question back (asking.py): no model call
            return ModelResponse([TextPart(self.run.ask_back)], model_name=self.model_name)
        self.budget.check(expected=self.estimate(messages))
        started = time.monotonic()
        try:
            response = await super().request(messages, model_settings, model_request_parameters)
        except ModelHTTPError as error:
            if is_quota_error(error.body):
                raise QuotaReached("Workers AI: the free allocation for today is used up") from error
            raise
        tokens = response.usage.input_tokens, response.usage.output_tokens
        ms = round((time.monotonic() - started) * 1000)
        self.run.add_usage(*tokens, self.budget.record(self.alias, *tokens), ms)
        return response

    def request_stream(self, *args: Any, **kwargs: Any) -> Any:
        raise NotImplementedError("streaming would bypass the Neuron guard")
