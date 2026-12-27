"""The write-up's screenshots: what design/post-shots.json publishes, and that the committed pictures were cut from it."""

import copy
import importlib.util
import struct
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("post_shots", ROOT / "scripts" / "post_shots.py")
post_shots = importlib.util.module_from_spec(spec)
spec.loader.exec_module(post_shots)
CONFIG = post_shots.load()
SHOTS = CONFIG["shots"]


def test_no_panel_shows_a_row_with_the_host_name():
    assert set(CONFIG["keep_out"]) == {"masuk-waktu-shot-02-tool-span.png", "masuk-waktu-shot-03-no-record-200.png"}
    assert post_shots.exposed(CONFIG) == []


def test_the_unreadable_bearing_row_is_left_out():
    config = copy.deepcopy(CONFIG)
    name = "masuk-waktu-shot-02-tool-span.png"
    [[top, bottom]] = config["left_out"][name]
    config["shots"][name]["panels"].append({"strips": [[1080, 1570]], "y": [top - 5, bottom + 5]})
    assert len(post_shots.exposed(config)) == 1


def test_the_calls_to_the_model_provider_are_left_out():
    """Their address holds an account number: one such row in the failed trace, three in the version 3 trace."""
    assert len(CONFIG["left_out"]["masuk-waktu-shot-jg-jakim-error.png"]) == 1
    assert len(CONFIG["left_out"]["masuk-waktu-shot-jg-v3-trace.png"]) == 3


ROWS = [(source, row) for rows in (CONFIG["keep_out"], CONFIG["left_out"]) for source in rows for row in rows[source]]


@pytest.mark.parametrize(("source", "row"), ROWS)
def test_a_panel_over_any_listed_row_is_refused(source, row):
    config = copy.deepcopy(CONFIG)
    config["shots"][next(iter(SHOTS))]["panels"].append({"source": source, "strips": [[281, 671]], "y": [row[0] - 5, row[0] + 5]})
    assert len(post_shots.exposed(config)) == 1


@pytest.mark.parametrize("via_source", [False, True])
def test_a_panel_over_a_kept_out_row_is_found(via_source):
    config = copy.deepcopy(CONFIG)
    owner = "masuk-waktu-shot-02-tool-span.png"
    name = "masuk-waktu-shot-11-v1-v3-zone.png" if via_source else owner
    panel = {"strips": [[1080, 1570]], "y": [600, 620]} | ({"source": owner} if via_source else {})
    config["shots"][name]["panels"].append(panel)
    assert len(post_shots.exposed(config)) == 1


@pytest.mark.parametrize("name", SHOTS)
def test_the_committed_picture_has_the_size_the_config_gives(name):
    head = (ROOT / "public" / "post" / name).read_bytes()[:24]
    assert head[:8] == b"\x89PNG\r\n\x1a\n"
    assert struct.unpack(">II", head[16:24]) == post_shots.layout(CONFIG, SHOTS[name])["size"]


@pytest.mark.parametrize("name", SHOTS)
def test_width_text_size_and_marks_are_within_the_limits(name):
    shot = SHOTS[name]
    plan = post_shots.layout(CONFIG, shot)
    assert plan["size"][0] <= CONFIG["max_width"]
    assert post_shots.text_px(CONFIG, shot) >= CONFIG["min_text_px"]
    assert len(shot["marks"]) == len(shot["legend"]) > 0
    for mark in shot["marks"]:
        post_shots.mark_box(shot, plan["places"], mark)


@pytest.mark.parametrize("name", SHOTS)
def test_every_numbered_circle_is_whole(name):
    """A circle past the edge is cut in half and its number cannot be read. One pixel of slack: the eye cannot see it."""
    shot = SHOTS[name]
    plan = post_shots.layout(CONFIG, shot)
    for number, mark in enumerate(shot["marks"], 1):
        for centre, limit in zip(post_shots.badge_at(shot, plan["places"], mark), plan["size"]):
            assert post_shots.BADGE - 1 <= centre <= limit - post_shots.BADGE + 1, f"circle {number}"


def test_every_published_sentry_shot_is_cut_from_the_config():
    assert {file.name for file in (ROOT / "public" / "post").glob("masuk-waktu-shot-*.png")} == set(SHOTS)


def test_a_mark_outside_its_panel_is_refused():
    shot = copy.deepcopy(SHOTS["masuk-waktu-shot-02-tool-span.png"])
    shot["marks"][0]["box"] = [1268, 100, 1312, 120]
    with pytest.raises(ValueError):
        post_shots.mark_box(shot, post_shots.layout(CONFIG, shot)["places"], shot["marks"][0])


PAIR = "masuk-waktu-shot-14-langkawi-pair.png"


def test_a_pair_is_checked_against_the_rows_of_both_captures():
    config = copy.deepcopy(CONFIG)
    owner = "masuk-waktu-shot-02-tool-span.png"
    for sources in ([owner, "other.png"], ["other.png", owner]):
        config["shots"][PAIR]["panels"] = [{"source": sources, "strips": [[1080, 1200], [1080, 1200]], "y": [600, 620]}]
        assert post_shots.exposed(config) == [f"{PAIR} panel 0"]


def test_a_pair_needs_one_capture_for_each_strip():
    with pytest.raises(ValueError):
        post_shots.per_strip({"source": ["one.png"], "strips": [[0, 10], [0, 10]]}, "source")


def test_a_mark_on_the_second_capture_lands_in_the_second_column():
    shot = SHOTS[PAIR]
    places = post_shots.layout(CONFIG, shot)["places"]
    english, malay = (post_shots.mark_box(shot, places, mark) for mark in shot["marks"][:2])
    assert english[0] < places[0]["lefts"][1] <= malay[0]
    assert english[1] == malay[1]


def test_the_pair_shows_only_the_side_panel():
    """Left of it is the span tree, whose rows carry the model provider's address with an account number in it."""
    for panel in SHOTS[PAIR]["panels"]:
        assert all(left >= 1062 for left, _ in panel["strips"])


def test_the_experiment_shows_the_whole_table_and_nothing_of_the_sidebar():
    """All ten rows, the errors and the made-up times in English too. Left of x = 624 are the sidebar and the account's avatar."""
    search, rows = SHOTS["masuk-waktu-shot-15-empty-by-language.png"]["panels"]
    assert rows["y"][0] <= 600 and rows["y"][1] >= 1100
    assert all(left >= 624 for panel in (search, rows) for left, _ in panel["strips"])


def test_stamp_replaces_an_old_hash_and_leaves_other_addresses_alone():
    name = next(iter(SHOTS))
    base = f"https://example.org/post/{name}"
    once = post_shots.stamped(f"![a]({base}?v=0000000000) https://example.org/post/missing.png")
    assert "0000000000" not in once and f"{name}?v=" in once and once.endswith("/missing.png")
    assert post_shots.stamped(once) == once
