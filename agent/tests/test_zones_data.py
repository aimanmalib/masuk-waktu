"""The committed zone list and aliases: complete, and every alias points at a place JAKIM itself names."""

import pytest

from masuk_waktu.settings import config, data

ZONES = {zone["code"]: zone for zone in data("zones")}
ALIASES = data("aliases")


def test_sixty_distinct_zones_with_state_text_and_places():
    assert len(data("zones")) == len(ZONES) == config("jakim")["zones_page"]["expected_zones"] == 60
    for zone in ZONES.values():
        assert zone["state"] and zone["text"] and zone["places"], zone["code"]


def test_johor_bahru_is_jhr02_and_jhr01_is_two_islands():
    assert "Johor Bahru" in ZONES["JHR02"]["places"]
    assert ZONES["JHR01"]["places"] == ["Pulau Aur", "Pulau Pemanggil"]


def test_only_divisions_split_by_jakim_belong_to_two_zones():
    owners: dict[str, list[str]] = {}
    for zone in ZONES.values():
        for place in zone["places"]:
            owners.setdefault(place.casefold(), []).append(zone["code"])
    shared = {place: codes for place, codes in owners.items() if len(codes) > 1}
    assert shared == {
        "bahagian sandakan": ["SBH01", "SBH02"],
        "bahagian tawau": ["SBH03", "SBH04"],
        "bahagian pendalaman": ["SBH08", "SBH09"],
    }


@pytest.mark.parametrize("row", ALIASES, ids=lambda row: row["alias"])
def test_alias_names_a_listed_place_with_reason_and_source(row):
    assert row["place"] in ZONES[row["code"]]["places"]
    assert row["sebab"] and row["sumber"]


def test_aliases_are_unique_and_do_not_shadow_a_listed_place():
    names = [row["alias"].casefold() for row in ALIASES]
    listed = {place.casefold() for zone in ZONES.values() for place in zone["places"]}
    assert len(names) == len(set(names))
    assert not listed & set(names)
