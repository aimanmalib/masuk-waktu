"""Version 3.1 answers in the language of the question it was just asked, not of the turn before.

The language is found by counting everyday words (agent/config/answers.json), so it costs no model call. A question with
none, such as "Johor Bahru", keeps the language of the conversation, then of the page it was typed on.
"""

import re

from pydantic_ai import ModelRetry, RunContext

from .observability import annotate
from .settings import config

WORD = re.compile(r"[a-z]+(?:'[a-z]+)?")


def detect(text: str) -> str | None:
    """`detect("Esok pukul berapa?")` is "ms"; None when neither language has more words than the other."""
    found = WORD.findall(text.lower().replace("’", "'"))
    words = config("answers")["language"]["words"]
    counts = {lang: sum(word in known for word in found) for lang, known in words.items()}
    best = max(counts, key=lambda lang: counts[lang])
    return best if list(counts.values()).count(counts[best]) == 1 else None


def instruction(lang: str | None) -> str:
    """The line at the end of the prompt; empty when the language is not known."""
    settings = config("answers")["language"]
    return settings["instruction"].replace("{name}", settings["names"][lang]) if lang else ""


def check(ctx: RunContext, answer: str) -> str:
    """An output validator: an answer in the other language goes back once. The last attempt is let through, because a
    right time in the wrong language is worth more to the visitor than no answer."""
    wanted, written = ctx.deps.language, detect(answer)
    annotate({"question.lang": wanted, "answer.lang": written})
    if wanted is None or written in (None, wanted) or ctx.last_attempt:
        return answer
    name = config("answers")["language"]["names"][wanted]
    raise ModelRetry(f"The question is in {name}. Give the same answer in {name}, with the same place and times.")
