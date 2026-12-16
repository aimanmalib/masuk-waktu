"""find_zone: exact first, fuzzy only when nothing is exact, ask when a name belongs to more than one zone."""

import difflib
import json

import pytest

from masuk_waktu.settings import config, data
from masuk_waktu.zones import find_zone, index, normalise

ZONES = {zone["code"]: zone for zone in data("zones")}
SHARED = {"bahagian sandakan", "bahagian tawau", "bahagian pendalaman"}


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("  Johor   BAHRU ", "johor bahru"),
        ("Sg. Siput", "sg siput"),
        ("Kampung Gajah", "gajah"),
        ("Kg. Gajah", "gajah"),
        ("Bandar Baru Bangi", "baru bangi"),
        ("Bandar", "bandar"),
        ("Pérlis", "perlis"),
        ("Kota-Kinabalu", "kota kinabalu"),
    ],
)
def test_normalise(raw, expected):
    assert normalise(raw) == expected


def test_johor_bahru_is_jhr02_exact():
    result = find_zone("Johor Bahru")
    assert (result.status, result.code, result.match, result.state) == ("found", "JHR02", "exact", "Johor")
    assert result.text == ZONES["JHR02"]["text"]


@pytest.mark.parametrize("zone", data("zones"), ids=lambda zone: zone["code"])
def test_every_jakim_place_finds_its_own_zone(zone):
    for place in zone["places"]:
        result = find_zone(place)
        if place.casefold() in SHARED:
            assert result.status == "ambiguous" and zone["code"] in {c["code"] for c in result.candidates}
        else:
            assert (result.status, result.code, result.match) == ("found", zone["code"], "exact"), place


@pytest.mark.parametrize("row", data("aliases"), ids=lambda row: row["alias"])
def test_every_alias_finds_its_zone(row):
    result = find_zone(row["alias"])
    assert (result.status, result.code, result.match) == ("found", row["code"], "exact")


def test_zone_code_is_accepted_in_any_case():
    assert find_zone("jhr02").code == "JHR02"


def test_state_with_one_zone_is_found_and_with_many_is_ambiguous():
    assert find_zone("Perlis").code == "PLS01"
    johor = find_zone("Johor")
    assert johor.status == "ambiguous"
    assert {c["code"] for c in johor.candidates} == {code for code, zone in ZONES.items() if zone["state"] == "Johor"}


def test_division_jakim_splits_in_two_is_ambiguous():
    result = find_zone("Bahagian Tawau")
    assert result.status == "ambiguous" and result.code is None
    assert {c["code"] for c in result.candidates} == {"SBH03", "SBH04"}


def test_prefix_is_ignored_on_both_sides():
    assert find_zone("Kampung Gajah").code == find_zone("Kg Gajah").code
    assert find_zone("Patarikan").code == find_zone("Kampung Patarikan").code


def test_typo_is_matched_fuzzily_above_the_cutoff():
    result = find_zone("Johor Baharu")
    assert (result.status, result.code, result.match, result.matched) == ("found", "JHR02", "fuzzy", "Johor Bahru")
    assert difflib.SequenceMatcher(None, "johor baharu", "johor bahru").ratio() >= config("agent")["fuzzy_cutoff"]


def test_exact_wins_over_a_closer_looking_fuzzy_name():
    assert find_zone("Kulai").match == "exact"


def test_fuzzy_never_picks_between_two_zones():
    close = [name for name in index() if difflib.SequenceMatcher(None, "bahagian tawaw", name).ratio() >= 0.88]
    assert {e.code for name in close for e in index()[name]} == {"SBH03", "SBH04"}
    assert find_zone("Bahagian Tawaw").status == "ambiguous"


def test_unknown_place_is_not_found_with_a_hint():
    result = find_zone("Johor Bahroo Selatan")
    assert result.status == "not_found" and result.code is None
    assert 0 < len(result.hint) <= config("agent")["zone_hint"]["limit"]
    assert find_zone("Atlantis").status == "not_found"


@pytest.mark.parametrize("query", ["", "   ", "?!"])
def test_empty_query_is_not_found_without_hint(query):
    assert find_zone(query).to_dict() == {"query": query, "status": "not_found"}


def test_tool_answer_is_small():
    assert len(json.dumps(find_zone("Johor").to_dict())) < 600
    assert set(find_zone("JB").to_dict()) == {"query", "status", "code", "state", "text", "matched", "match"}
