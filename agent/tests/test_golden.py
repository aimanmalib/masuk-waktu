"""The golden set: its shape, the cases the write-up depends on, and that every expected zone has a source.

The fixtures pin the shape and a few fixed facts of JAKIM's zone list, not who answers what: the scorer does that later.
"""

import copy
import importlib.util
import json
from collections import Counter
from pathlib import Path

import pytest

from masuk_waktu.settings import config, data

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "build_golden.py"
spec_loader = importlib.util.spec_from_file_location("build_golden", SCRIPT)
build_golden = importlib.util.module_from_spec(spec_loader)
spec_loader.loader.exec_module(build_golden)

GOLDEN = json.loads((ROOT / "eval" / "golden.json").read_text(encoding="utf-8"))
SPEC = json.loads((ROOT / "eval" / "golden_spec.json").read_text(encoding="utf-8"))
CASES, SPECIAL = GOLDEN["cases"], GOLDEN["special"]
CITIES = json.loads((Path(__file__).parent / "fixtures" / "probe_cities.json").read_text(encoding="utf-8"))["cities"]
ZONES = {zone["code"]: zone for zone in data("zones")}
CASE_KEYS = {"id", "lang", "question", "place", "prayer", "day_offset", "expected_zone", "zone_source"}


def test_committed_file_is_what_the_builder_writes():
    text = (ROOT / "eval" / "golden.json").read_text(encoding="utf-8")
    assert text == build_golden.render(build_golden.build())
    assert build_golden.main(["--check"]) == 0


def test_52_cases_and_6_special_with_unique_ids():
    assert (len(CASES), len(SPECIAL)) == (52, 6)
    ids = [case["id"] for case in CASES + SPECIAL]
    assert len(ids) == len(set(ids))


def test_case_schema():
    prayers = config("jakim")["prayers"]
    for case in CASES:
        assert set(case) == CASE_KEYS, case["id"]
        assert case["lang"] in ("ms", "en")
        assert case["prayer"] in prayers
        assert case["day_offset"] in (0, 1)
        asked_tomorrow = SPEC["days"]["tomorrow"][case["lang"]] in case["question"]
        assert case["day_offset"] == int(asked_tomorrow), case["id"]
        assert case["expected_zone"] in ZONES
        assert case["place"] in case["question"]
        assert prayers[case["prayer"]][case["lang"]] in case["question"]
        assert case["id"].endswith(f"-{case['prayer']}-{case['lang']}")


def test_the_cities_are_the_26_probe_cities_and_get_the_same_zone():
    assert {case["place"]: case["expected_zone"] for case in CASES} == CITIES


def test_each_city_asks_the_same_thing_in_both_languages():
    pairs: dict[str, list[dict]] = {}
    for case in CASES:
        pairs.setdefault(case["place"], []).append(case)
    for place, pair in pairs.items():
        assert sorted(case["lang"] for case in pair) == ["en", "ms"], place
        assert len({(case["prayer"], case["day_offset"], case["expected_zone"]) for case in pair}) == 1, place


def test_johor_bahru_maghrib_today_in_both_languages():
    by_id = {case["id"]: case for case in CASES}
    for lang in ("ms", "en"):
        case = by_id[f"jb-maghrib-{lang}"]
        assert (case["place"], case["prayer"], case["day_offset"], case["expected_zone"]) == ("Johor Bahru", "maghrib", 0, "JHR02")
    assert by_id["jb-maghrib-ms"]["question"] == "Pukul berapa Maghrib di Johor Bahru hari ini?"


def test_about_a_third_ask_about_tomorrow_and_every_prayer_is_asked():
    tomorrow = sum(case["day_offset"] == 1 for case in CASES)
    assert abs(tomorrow - len(CASES) / 3) < 1
    counts = Counter(case["prayer"] for case in CASES)
    assert set(counts) == set(SPEC["prayers"])
    assert max(counts.values()) - min(counts.values()) <= 2


def _backed(place: str, code: str, source: dict) -> None:
    zone = ZONES[code]
    if source["kind"] == "zone_text":
        assert source["place"] in zone["places"] and source["text"] == zone["text"]
        prefixes = config("agent")["place_prefixes"]
        assert source["place"].casefold() in {place.casefold(), *(f"{p} {place}".casefold() for p in prefixes)}
    else:
        row = {key: source[key] for key in ("alias", "place", "sebab", "sumber")} | {"code": code}
        assert row in data("aliases") and row["alias"].casefold() == place.casefold()
        assert row["place"] in zone["places"]


@pytest.mark.parametrize("case", CASES, ids=[case["id"] for case in CASES])
def test_expected_zone_is_backed_by_jakim_text_or_an_alias(case):
    _backed(case["place"], case["expected_zone"], case["zone_source"])


def test_special_cases():
    by_id = {case["id"]: case for case in SPECIAL}
    assert {case["expect"] for case in SPECIAL} == {"answer", "ask", "decline"}
    for case in SPECIAL:
        assert case["day_offset"] == 0, case["id"]
        if case["expect"] == "answer":
            _backed(case["place"], case["expected_zone"], case["zone_source"])
        else:
            assert case["expected_zone"] is None
    assert by_id["special-real-island"]["expected_zone"] == "JHR01"
    assert by_id["special-other-spelling"]["expected_zone"] == "JHR02"
    assert "Johor Baru" in by_id["special-other-spelling"]["question"]
    assert by_id["special-two-zones"]["candidates"] == ["SBH01", "SBH02"]
    assert by_id["special-no-place"]["place"] is None


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (lambda spec: spec["cities"].append(["Atlantis", "atlantis"]), "found none"),
        (lambda spec: spec["cities"].append(["Bahagian Sandakan", "bs"]), "SBH01"),
        (lambda spec: spec["cities"].append(["Kuala Lumpur", "jb"]), "repeat"),
        (lambda spec: spec["special"][4].update(lookup="Muar"), "cannot expect"),
        (lambda spec: spec["special"][3].update(lookup="Muar"), "two or more zones"),
    ],
    ids=["unknown-place", "place-in-two-zones", "repeated-id", "decline-a-real-place", "ask-with-one-zone"],
)
def test_builder_refuses_a_spec_it_cannot_back(change, message):
    spec = copy.deepcopy(SPEC)
    change(spec)
    with pytest.raises(build_golden.GoldenError, match=message):
        build_golden.build(spec)


def test_check_fails_when_the_file_is_out_of_date(tmp_path, monkeypatch):
    stale = tmp_path / "golden.json"
    stale.write_text((ROOT / "eval" / "golden.json").read_text(encoding="utf-8").replace("JHR02", "JHR01", 1))
    monkeypatch.setattr(build_golden, "GOLDEN", stale)
    assert build_golden.main(["--check"]) == 1
