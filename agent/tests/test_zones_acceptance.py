"""Acceptance of find_zone: the 26 probe cities and the six special cases of the evaluation plan.

The resolver only names a zone or says why it cannot. What the agent then writes ("which place?", "JAKIM covers Malaysia
only") is measured by the evaluation, not here.
"""

import json
from pathlib import Path

import pytest

from masuk_waktu.settings import data
from masuk_waktu.zones import find_zone

CITIES = json.loads((Path(__file__).parent / "fixtures" / "probe_cities.json").read_text(encoding="utf-8"))["cities"]
TEXT = {zone["code"]: zone["text"].casefold() for zone in data("zones")}
ALIASES = {(row["alias"], row["code"]) for row in data("aliases")}


def test_there_are_26_probe_cities():
    assert len(CITIES) == 26


@pytest.mark.parametrize(("city", "code"), CITIES.items(), ids=CITIES)
def test_probe_city_resolves_exactly(city, code):
    assert city.casefold() in TEXT[code] or (city, code) in ALIASES, "expected zone has no source"
    result = find_zone(city)
    assert (result.status, result.code, result.match) == ("found", code, "exact")


@pytest.mark.parametrize(
    ("query", "code", "match"),
    [("Pulau Aur", "JHR01", "exact"), ("Johor Baru", "JHR02", "fuzzy"), ("KL", "WLY01", "exact")],
    ids=["real-island", "other-spelling", "short-form"],
)
def test_special_case_with_one_zone(query, code, match):
    result = find_zone(query)
    assert (result.status, result.code, result.match) == ("found", code, match)


def test_special_case_place_in_two_zones_asks():
    result = find_zone("Bahagian Sandakan")
    assert (result.status, result.code) == ("ambiguous", None)
    assert [candidate["code"] for candidate in result.candidates] == ["SBH01", "SBH02"]


def test_special_case_outside_malaysia_suggests_nothing():
    for query in ("Singapore", "Singapura"):
        assert find_zone(query).to_dict() == {"query": query, "status": "not_found"}


def test_special_case_question_without_a_place_gets_no_zone():
    for query in ("", "Maghrib bila?"):
        assert find_zone(query).to_dict() == {"query": query, "status": "not_found"}
