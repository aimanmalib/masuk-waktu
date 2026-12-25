"""Version 3.2's question back, decided by code and not by the model.

Version 3.1 left the question back to the model. Asked about a whole state, it sometimes looked up a town nobody named
("Selangor" became "Gombak") and gave that town's time. Here `find_zone` only looks up a place the visitor wrote, in this
question or an earlier turn, or one that finds the same zone as something they wrote ("kat jb" lets "Johor Bahru" through).
A place that is not one zone, a place nobody named, or no place at all ends the run with a fixed sentence from
agent/config/answers.json ("ask_back") that lists the zones by JAKIM's own names: no time, no zone code, no model call.
"""

from functools import cache

from pydantic_ai import RunContext

from .observability import annotate
from .scope import asks_for_place, declines
from .scope import check as scope_check
from .settings import config
from .zones import ZoneResult, index, normalise, zones
from .zones import find_zone as resolve


@cache
def _resolve(key: str) -> ZoneResult:
    return resolve(key)


def phrases(text: str) -> list[str]:
    """Every run of up to as many words as the longest place name, normalised: "kat jb" gives "kat", "kat jb", "jb"."""
    words, longest = normalise(text).split(), max(len(name.split()) for name in index())
    return [" ".join(words[start:start + size]) for start in range(len(words)) for size in range(1, longest + 1)
            if start + size <= len(words)]


def named(text: str) -> set[str]:
    """The phrases of `text` that may name a place. A place whose name is also an everyday word (`everyday` in answers.json:
    "belum" is "not yet") counts only right after one of its `after` words ("di Belum"), or as the whole text."""
    rule, words = config("answers")["ask_back"]["everyday"], normalise(text).split()
    pairs = set(zip(words, words[1:], strict=False))
    unnamed = {word for word in rule["words"] if words != [word] and not any((before, word) in pairs for before in rule["after"])}
    return set(phrases(text)) - unnamed


def accepts(place: str, said: tuple[str, ...]) -> bool:
    """Whether `find_zone(place)` may run: the visitor wrote `place`, or wrote something that finds the same one zone."""
    key = normalise(place)
    if not key:
        return False
    written = {phrase for text in said for phrase in named(text)}
    if key in written:
        return True
    target = _resolve(key)
    return target.status == "found" and any(
        (seen := _resolve(phrase)).status == "found" and seen.code == target.code for phrase in written
    )


def zones_in(said: tuple[str, ...]) -> list[str]:
    """The zone codes of the first text (latest first) that names a place with several zones, such as a state."""
    names = index()
    for text in reversed(said):
        codes = [entry.code for phrase in phrases(text) for entry in names.get(phrase, ())
                 if len({other.code for other in names[phrase]}) > 1]
        if codes:
            return list(dict.fromkeys(codes))
    return []


def sentence(kind: str, lang: str | None, codes: list[str] | None = None) -> str:
    """The fixed question back. `kind` is "zones", "near", "not_found" or "no_place"; a list with no zones in it falls back
    to the general sentence."""
    settings = config("answers")
    lang = lang or settings["refusal_default"]
    words = settings["ask_back"]
    if kind in ("zones", "near") and not codes:
        kind = "not_found" if kind == "near" else "no_place"
    listed = words["zone_separator"].join(zones()[code]["text"] for code in codes or [])
    return words[kind][lang].replace("{zones}", listed)


def for_result(result: ZoneResult, lang: str | None) -> str | None:
    """The question back for what `find_zone` found; None when it found one zone."""
    if result.status == "ambiguous":
        return sentence("zones", lang, [zone["code"] for zone in result.candidates])
    if result.status == "not_found":
        codes = [_resolve(normalise(name)).code for name in result.hint]
        return sentence("near", lang, list(dict.fromkeys(code for code in codes if code)))
    return None


def for_unnamed(said: tuple[str, ...], lang: str | None) -> str:
    """The question back when the visitor named no single place: the zones of a state they wrote, else the general one."""
    return sentence("zones", lang, zones_in(said))


def check(ctx: RunContext, answer: str) -> str:
    """Version 3.2's output validator, in place of version 3.1's `scope.check`. A run a tool ended with a question back
    keeps it; a question back the model wrote without a tool is replaced by the fixed one; the rest is version 3.1's rule."""
    run = ctx.deps.run
    if run.ask_back is not None:
        return run.ask_back
    if run.tool_calls or not asks_for_place(answer) or declines(answer):
        return scope_check(ctx, answer)
    run.ask_back = for_unnamed(ctx.deps.said, ctx.deps.language)
    annotate({"answer.ask_back": "no_place"})
    return run.ask_back
