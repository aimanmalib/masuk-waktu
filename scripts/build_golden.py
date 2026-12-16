"""Build eval/golden.json, the fixed question set every agent version is scored on.

    uv run --project agent python scripts/build_golden.py           # write eval/golden.json
    uv run --project agent python scripts/build_golden.py --check   # exit 1 if the file is out of date

Input is eval/golden_spec.json. The expected zone of each place is looked up here, in JAKIM's zone text
(agent/data/zones.json) or in an alias with a reason (agent/data/aliases.json), never typed by hand. This lookup is
deliberately simpler than the agent's resolver (masuk_waktu.zones) so the answer key does not share its mistakes:
exact names only, plus the "Bandar <name>" form JAKIM uses for some towns.
"""

import json
import sys
from pathlib import Path
from typing import Any

from masuk_waktu.settings import config, data

ROOT = Path(__file__).resolve().parents[1]
SPEC = ROOT / "eval" / "golden_spec.json"
GOLDEN = ROOT / "eval" / "golden.json"
ABOUT = (
    "Golden question set, written by scripts/build_golden.py from eval/golden_spec.json; do not edit by hand. "
    "`day_offset` counts days from the Malaysian calendar day of the run (Asia/Kuala_Lumpur): 0 is today, 1 is "
    "tomorrow; the right time is read from JAKIM "
    "for `expected_zone` on that day when the case is scored. `zone_source` says where the expected zone comes from."
)


class GoldenError(ValueError):
    """A place in the spec has no single zone backed by JAKIM's text or an alias."""


def zone_sources(place: str) -> list[dict[str, Any]]:
    """Every zone that names `place`: in JAKIM's own list of places first, then in the aliases."""
    wanted = place.casefold()
    prefixed = {f"{prefix} {wanted}" for prefix in config("agent")["place_prefixes"]}
    found = []
    for zone in data("zones"):
        for listed in zone["places"]:
            if listed.casefold() == wanted or listed.casefold() in prefixed:
                found.append({"code": zone["code"], "kind": "zone_text", "place": listed, "text": zone["text"]})
                break
    if found:
        return found
    return [
        {"code": row["code"], "kind": "alias", "place": row["place"], "alias": row["alias"],
         "sebab": row["sebab"], "sumber": row["sumber"]}
        for row in data("aliases")
        if row["alias"].casefold() == wanted
    ]


def one_zone(place: str) -> tuple[str, dict[str, Any]]:
    sources = zone_sources(place)
    codes = sorted({source["code"] for source in sources})
    if len(codes) != 1:
        raise GoldenError(f"{place!r}: expected one zone, found {codes or 'none'}")
    source = {key: value for key, value in sources[0].items() if key != "code"}
    return codes[0], source


def question(spec: dict[str, Any], lang: str, prayer: str, place: str, day: str, turn: int) -> str:
    templates = spec["templates"][lang]
    name = config("jakim")["prayers"][prayer][lang]
    return templates[turn % len(templates)].format(prayer=name, place=place, day=spec["days"][day][lang])


def cases(spec: dict[str, Any]) -> list[dict[str, Any]]:
    """Each city once per language. Prayer and day turn with the city's distance from the anchor city, so the anchor
    gets its prayer "today", every `tomorrow_every`-th city asks about tomorrow, and both languages ask the same thing."""
    slugs = [slug for _, slug in spec["cities"]]
    anchor = spec["anchor"]
    if anchor["day"] != "today":
        raise GoldenError("the anchor case asks about today")
    start = slugs.index(anchor["slug"])
    first = spec["prayers"].index(anchor["prayer"])
    out = []
    for position, (place, slug) in enumerate(spec["cities"]):
        turn = position - start
        prayer = spec["prayers"][(first + turn) % len(spec["prayers"])]
        day = "tomorrow" if turn % spec["tomorrow_every"] == 1 else "today"
        code, source = one_zone(place)
        for lang in spec["languages"]:
            out.append({
                "id": f"{slug}-{prayer}-{lang}", "lang": lang, "question": question(spec, lang, prayer, place, day, turn),
                "place": place, "prayer": prayer, "day_offset": spec["days"][day]["offset"],
                "expected_zone": code, "zone_source": source,
            })
    return out


def special(spec: dict[str, Any]) -> list[dict[str, Any]]:
    """The six cases outside the 52: what the agent should do (`expect`) and, where it should answer, which zone."""
    out = []
    for case in spec["special"]:
        row = {key: case[key] for key in ("id", "lang", "question", "expect", "prayer")}
        row["day_offset"] = spec["days"][case["day"]]["offset"]
        lookup = case["lookup"]
        sources = zone_sources(lookup) if lookup else []
        codes = sorted({source["code"] for source in sources})
        if case["expect"] == "answer":
            row["expected_zone"], row["zone_source"] = one_zone(lookup)
        elif case["expect"] == "ask" and lookup:
            if len(codes) < 2:
                raise GoldenError(f"{case['id']}: asking needs a place in two or more zones, found {codes}")
            row["expected_zone"], row["candidates"] = None, codes
        else:
            if codes:
                raise GoldenError(f"{case['id']}: {lookup!r} is in {codes}, so it cannot expect {case['expect']!r}")
            row["expected_zone"] = None
        row["place"], row["why"] = lookup, case["why"]
        out.append(row)
    return out


def build(spec: dict[str, Any] | None = None) -> dict[str, Any]:
    spec = spec or json.loads(SPEC.read_text(encoding="utf-8"))
    built = {"_about": ABOUT, "cases": cases(spec), "special": special(spec)}
    ids = [case["id"] for case in built["cases"] + built["special"]]
    if len(ids) != len(set(ids)):
        raise GoldenError("case ids repeat")
    return built


def render(golden: dict[str, Any]) -> str:
    """One case per line, so a diff shows which case changed."""
    def rows(items: list[dict[str, Any]]) -> str:
        return ",\n".join("    " + json.dumps(item, ensure_ascii=False) for item in items)

    return (
        "{\n"
        f'  "_about": {json.dumps(golden["_about"], ensure_ascii=False)},\n'
        f'  "cases": [\n{rows(golden["cases"])}\n  ],\n'
        f'  "special": [\n{rows(golden["special"])}\n  ]\n'
        "}\n"
    )


def main(argv: list[str]) -> int:
    text = render(build())
    if "--check" in argv:
        current = GOLDEN.read_text(encoding="utf-8") if GOLDEN.exists() else ""
        if current != text:
            print("eval/golden.json is out of date: run scripts/build_golden.py", file=sys.stderr)
            return 1
        return 0
    GOLDEN.write_text(text, encoding="utf-8")
    golden = json.loads(text)
    print(f"wrote {GOLDEN.relative_to(ROOT)}: {len(golden['cases'])} cases + {len(golden['special'])} special")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
