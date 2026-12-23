"""Zone resolver behind version 3's `find_zone`: a place name in, one JAKIM zone out, or a reason to ask.

Names come from JAKIM's own zone text (agent/data/zones.json), aliases with a reason (agent/data/aliases.json), state
names and zone codes. Matching is exact on a normalised form first; a fuzzy match (difflib, `fuzzy_cutoff` in
agent/config/agent.json) is tried only when nothing matches exactly. More than one zone is `ambiguous`, so the agent asks
instead of guessing; no zone is `not_found` with a few close names as a hint.
"""

import difflib
import re
import unicodedata
from dataclasses import asdict, dataclass, field
from functools import cache
from typing import Any, Literal

from .settings import config, data

Status = Literal["found", "ambiguous", "not_found"]


@dataclass(frozen=True)
class Entry:
    """One name that points at one zone."""

    code: str
    name: str
    source: Literal["zone", "alias", "state", "code"]


@dataclass(frozen=True)
class ZoneResult:
    query: str
    status: Status
    code: str | None = None
    state: str | None = None
    text: str | None = None
    matched: str | None = None
    match: Literal["exact", "fuzzy"] | None = None
    candidates: list[dict[str, str]] = field(default_factory=list)
    hint: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        """Only the fields that say something, so the tool answer stays small."""
        return {key: value for key, value in asdict(self).items() if value not in (None, [])}


def normalise(name: str) -> str:
    """Lower case, no accents or punctuation, single spaces, and a leading "Bandar"/"Kg"/"Kampung" dropped."""
    text = unicodedata.normalize("NFKD", name)
    text = "".join(char for char in text if not unicodedata.combining(char)).casefold()
    words = re.sub(r"[^\w]+", " ", text).split()
    prefixes = set(config("agent")["place_prefixes"])
    while len(words) > 1 and words[0] in prefixes:
        words = words[1:]
    return " ".join(words)


@cache
def zones() -> dict[str, dict[str, Any]]:
    return {zone["code"]: zone for zone in data("zones")}


@cache
def index() -> dict[str, tuple[Entry, ...]]:
    """Normalised name -> every entry carrying it. Built once from the data files."""
    entries: list[Entry] = []
    for zone in data("zones"):
        entries.append(Entry(zone["code"], zone["code"], "code"))
        entries.append(Entry(zone["code"], zone["state"], "state"))
        entries.extend(Entry(zone["code"], place, "zone") for place in zone["places"])
    entries.extend(Entry(row["code"], row["alias"], "alias") for row in data("aliases"))
    found: dict[str, list[Entry]] = {}
    for entry in entries:
        key = normalise(entry.name)
        if key and entry not in found.setdefault(key, []):
            found[key].append(entry)
    return {key: tuple(value) for key, value in found.items()}


def _result(query: str, entries: list[Entry], match: Literal["exact", "fuzzy"]) -> ZoneResult:
    codes = sorted({entry.code for entry in entries})
    if len(codes) == 1:
        zone = zones()[codes[0]]
        return ZoneResult(query, "found", zone["code"], zone["state"], zone["text"], entries[0].name, match)
    candidates = [{"code": code, "state": zones()[code]["state"], "text": zones()[code]["text"]} for code in codes]
    return ZoneResult(query, "ambiguous", match=match, candidates=candidates)


def find_zone(query: str) -> ZoneResult:
    """`find_zone("Johor Bahru")` is JHR02; `find_zone("Johor")` is ambiguous; `find_zone("Atlantis")` is not found."""
    key = normalise(query)
    if not key:
        return ZoneResult(query, "not_found")
    names = index()
    if key in names:
        return _result(query, list(names[key]), "exact")
    agent = config("agent")
    close = difflib.get_close_matches(key, names, n=len(names), cutoff=agent["fuzzy_cutoff"])
    if close:
        return _result(query, [entry for name in close for entry in names[name]], "fuzzy")
    hint = agent["zone_hint"]
    near = difflib.get_close_matches(key, names, n=hint["limit"], cutoff=hint["cutoff"])
    return ZoneResult(query, "not_found", hint=[names[name][0].name for name in near])


def places_to_ask(result: ZoneResult) -> list[str]:
    """One place per zone of an ambiguous result, for the agent to ask about: the zone's first place that finds that zone
    when the user answers with it. "Bahagian Sandakan" lies in two zones, so it is never offered."""
    codes = [zone["code"] for zone in result.candidates]
    return [next(name for name in zones()[code]["places"] if find_zone(name).code == code) for code in codes]


def zone_table() -> str:
    """Version 2's prompt table, one zone per line, written from zones.json when the prompt is built."""
    return "\n".join(f"{zone['code']} | {zone['state']} | {zone['text']}" for zone in data("zones"))
