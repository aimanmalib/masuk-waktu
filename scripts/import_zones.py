"""Read JAKIM's prayer-time page once and write agent/data/zones.json.

    uv run --project agent python scripts/import_zones.py            # fetch the page (one request)
    uv run --project agent python scripts/import_zones.py page.html  # parse a saved copy

Each zone keeps JAKIM's own text untouched in `text`; `places` is that text split into single names.
"""

import json
import re
import sys
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

import httpx

from masuk_waktu.settings import DATA_DIR, config


class ZoneOptions(HTMLParser):
    """Collects the zone drop-down: <optgroup label=state><option value=CODE>CODE - places."""

    def __init__(self) -> None:
        super().__init__()
        self.state = ""
        self.code: str | None = None
        self.found: list[tuple[str, str, str]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = dict(attrs)
        if tag == "optgroup":
            self.state = (values.get("label") or "").strip()
        elif tag == "option" and re.fullmatch(r"[A-Z]{3}\d{2}", values.get("value") or ""):
            self.code = values["value"]

    def handle_endtag(self, tag: str) -> None:
        if tag == "option":
            self.code = None
        elif tag == "optgroup":
            self.state = ""

    def handle_data(self, data: str) -> None:
        if self.code:
            text = " ".join(data.split()).removeprefix(f"{self.code} - ")
            self.found.append((self.code, self.state, text))
            self.code = None


def _names(text: str) -> list[str]:
    """Split on commas and "dan" (and)."""
    return [name for part in re.split(r",|\bdan\b", text, flags=re.I) if (name := part.strip())]


def split_places(text: str, rules: dict[str, Any]) -> list[str]:
    """Single place names in JAKIM's order.

    "Bahagian Tawau (Timur)" gives the full name and the bare "Bahagian Tawau", which two zones share.
    Other brackets list smaller places: "Gua Musang (Daerah Galas Dan Bertam)" gives three names.
    """
    places: list[str] = []
    for outside, inside in re.findall(r"([^()]*)(?:\(([^()]*)\))?", text):
        names, inside = _names(outside), inside.strip()
        if inside in rules["part_qualifiers"]:
            names.append(f"{names[-1]} ({inside})")
        elif inside not in rules["drop_qualifiers"]:
            names += _names(inside)
        places += names
    whole_state = re.compile(rf"^{re.escape(rules['whole_state_prefix'])}\s+", re.I)
    places = [whole_state.sub("", place) for place in places]
    places = [place.title() if place.isupper() else place for place in places]
    return list(dict.fromkeys(place for place in places if place not in rules["not_a_place"]))


def parse_zones(html: str, rules: dict[str, Any]) -> list[dict[str, Any]]:
    parser = ZoneOptions()
    parser.feed(html)
    zones = [
        {"code": code, "state": state, "text": text, "places": split_places(text, rules)}
        for code, state, text in sorted(parser.found)
    ]
    codes = {zone["code"] for zone in zones}
    if len(zones) != rules["expected_zones"] or len(codes) != len(zones):
        raise ValueError(f"expected {rules['expected_zones']} zones, found {len(zones)} ({len(codes)} distinct)")
    if bad := [zone["code"] for zone in zones if not zone["state"] or not zone["places"]]:
        raise ValueError(f"zones without a state or places: {bad}")
    return zones


def main(argv: list[str]) -> None:
    jakim = config("jakim")
    rules = jakim["zones_page"]
    if argv:
        html = Path(argv[0]).read_text(encoding="utf-8")
    else:
        headers = {"User-Agent": jakim["user_agent"]}
        response = httpx.get(rules["url"], headers=headers, timeout=jakim["timeout_seconds"])
        response.raise_for_status()
        html = response.text
    zones = parse_zones(html, rules)
    target = DATA_DIR / "zones.json"
    target.write_text(json.dumps(zones, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{len(zones)} zones, {sum(len(zone['places']) for zone in zones)} places -> {target.name}")


if __name__ == "__main__":
    main(sys.argv[1:])
