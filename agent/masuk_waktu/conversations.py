"""What the agent remembers between the questions of one conversation: the turns so far and the zones it has found.

A follow-up such as "Esok?" reuses both: the model reads the earlier turns, and version 3 may ask for a zone it found
in an earlier turn without looking the place up again. How long a conversation lives and how many turns the model is
shown are in agent/config/agent.json ("conversation"). Kept in memory: one agent process, nothing written to disk.
"""

import time
from collections.abc import Callable
from dataclasses import dataclass, field

from pydantic_ai.messages import ModelMessage, ModelRequest, UserPromptPart

from .settings import config


@dataclass
class Conversation:
    turns: list[list[ModelMessage]] = field(default_factory=list)  # each turn's own messages, oldest first
    resolved: set[str] = field(default_factory=set)  # zone codes find_zone found in any turn
    last_seen: float = 0.0
    language: str | None = None  # of the latest question that showed one

    def history(self) -> list[ModelMessage]:
        """The messages the model is shown: the latest `max_turns` turns, whole, so no tool result loses its call."""
        keep = config("agent")["conversation"]["max_turns"]
        return [message for turn in self.turns[-keep:] for message in turn]

    def questions(self) -> tuple[str, ...]:
        """What the visitor wrote in the turns the model is shown, oldest first."""
        return tuple(part.content for message in self.history() if isinstance(message, ModelRequest)
                     for part in message.parts if isinstance(part, UserPromptPart) and isinstance(part.content, str))

    def add(self, messages: list[ModelMessage], at: float) -> None:
        keep = config("agent")["conversation"]["max_turns"]
        self.turns = [*self.turns, list(messages)][-keep:]
        self.last_seen = at


class Conversations:
    """Conversations by id. One idle longer than the TTL is forgotten; asking again starts a new one."""

    def __init__(self, clock: Callable[[], float] = time.monotonic):
        self.clock = clock
        self.open: dict[str, Conversation] = {}

    def get(self, conversation_id: str) -> Conversation:
        now = self.clock()
        self.forget_idle(now)
        conversation = self.open.setdefault(conversation_id, Conversation(last_seen=now))
        conversation.last_seen = now
        return conversation

    def forget_idle(self, now: float) -> None:
        ttl = config("agent")["conversation"]["ttl_minutes"] * 60
        for key in [key for key, conversation in self.open.items() if now - conversation.last_seen > ttl]:
            del self.open[key]
