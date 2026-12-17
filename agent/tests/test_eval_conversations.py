"""H6 offline: the scripted conversations file, and the runner asking each one as a single conversation."""

import asyncio
import json

from pydantic_ai.messages import ModelResponse, TextPart, ToolCallPart, ToolReturnPart, UserPromptPart
from pydantic_ai.models.function import FunctionModel

from test_eval_run import CASES, FAJR, MAGHRIB, ROOT, Allowance, rows, runner, score, settings
from test_eval_run import setup  # noqa: F401 (fixture)

TALKS = json.loads((ROOT / settings()["conversations"]).read_text(encoding="utf-8"))["conversations"]
ITEM = {"version": "v1", "alias": "70b", "set": "conversations", "repeat": 1}
TALK = {"id": "jb-ms", "lang": "ms", "place_case": "jb-maghrib-en", "turns": [
    {"question": "Pukul berapa Maghrib di Johor Bahru hari ini?", "prayer": "maghrib", "day_offset": 0},
    {"question": "Esok?", "prayer": "maghrib", "day_offset": 1},
    {"question": "Subuh hari ini pula?", "prayer": "fajr", "day_offset": 0},
]}

UNITS = [(TALK["id"], [turn | {"id": f"jb-ms-t{n}", "lang": "ms", "expected_zone": "JHR02"}
                       for n, turn in enumerate(TALK["turns"], 1)])]


def test_ten_scripted_conversations_of_three_turns_five_in_each_language():
    golden = {case["id"]: case for case in json.loads((ROOT / settings()["golden"]).read_text())["cases"]}
    assert len(TALKS) == 10 and len({talk["id"] for talk in TALKS}) == 10
    assert sorted(talk["lang"] for talk in TALKS) == ["en"] * 5 + ["ms"] * 5
    for talk in TALKS:
        place = golden[talk["place_case"]]["place"]
        first, *later = talk["turns"]
        assert len(talk["turns"]) == 3 and place in first["question"] and first["day_offset"] == 0
        assert all(place not in turn["question"] for turn in later), "only the first turn names the place"
        assert later[0]["day_offset"] == 1 and later[0]["prayer"] == first["prayer"]
        assert later[1]["prayer"] != first["prayer"]


def test_a_turn_takes_its_place_and_zone_from_the_named_golden_case():
    [(talk, turns)] = [unit for unit in runner.units("conversations") if unit[0] == TALKS[0]["id"]]
    golden = {case["id"]: case for case in runner.cases("golden")}[TALKS[0]["place_case"]]
    assert [turn["id"] for turn in turns] == [f"{talk}-t1", f"{talk}-t2", f"{talk}-t3"]
    assert {turn["expected_zone"] for turn in turns} == {golden["expected_zone"]}


def remembers(messages, info):
    """Calls JHR02 for the week when the newest message is a question, then reads the asked time from what JAKIM said;
    it answers only from the conversation, so a turn without the earlier ones cannot know the place."""
    asked = [part.content for message in messages for part in message.parts if isinstance(part, UserPromptPart)]
    if isinstance(messages[-1].parts[-1], UserPromptPart):
        if "Johor Bahru" not in " ".join(asked):
            return ModelResponse([TextPart("Di mana?")])
        return ModelResponse([ToolCallPart("get_prayer_times", {"zone": "JHR02", "period": "week"})])
    assert isinstance(messages[-1].parts[-1], ToolReturnPart)
    question = asked[-1]
    return ModelResponse([TextPart({"Esok?": MAGHRIB[1], "Subuh hari ini pula?": FAJR[0]}.get(question, MAGHRIB[0]))])


def test_every_turn_is_judged_and_tagged_with_one_conversation_id(setup, monkeypatch):  # noqa: F811
    monkeypatch.setattr(runner, "cases", lambda name: CASES)
    monkeypatch.setattr(runner, "units", lambda name: UNITS)
    evaluator = setup()
    evaluator.model_for = lambda alias: FunctionModel(remembers, model_name="scripted")
    assert asyncio.run(evaluator.queue([ITEM])) == runner.DONE
    written = rows(setup.raw)
    assert [(row["case"], row["failure"]) for row in written] == [
        ("jb-ms-t1", "ok"), ("jb-ms-t2", "ok"), ("jb-ms-t3", "ok")]
    assert {row["conversation"] for row in written} == {f"{written[0]['run']}-jb-ms"}
    spans = [span["attributes"] for span in setup.box.spans()
             if span["attributes"].get("sentry.op") == "gen_ai.invoke_agent"]
    assert {span.get("gen_ai.conversation.id") for span in spans} == {written[0]["conversation"]}


def test_a_conversation_stopped_halfway_is_asked_again_from_the_start(setup, monkeypatch, tmp_path):  # noqa: F811
    monkeypatch.setattr(runner, "units", lambda name: UNITS)
    stopped = setup(budget=Allowance(tmp_path / "a.sqlite", 3))
    stopped.model_for = lambda alias: FunctionModel(remembers, model_name="scripted")
    assert asyncio.run(stopped.queue([ITEM])) == runner.PAUSED
    assert rows(setup.raw) == []
    again = setup(budget=Allowance(tmp_path / "b.sqlite", 99))
    again.model_for = lambda alias: FunctionModel(remembers, model_name="scripted")
    assert asyncio.run(again.queue([ITEM])) == runner.DONE
    assert [(row["case"], row["correct"]) for row in rows(setup.raw)] == [
        ("jb-ms-t1", True), ("jb-ms-t2", True), ("jb-ms-t3", True)]


def test_the_scorer_reports_h6_turns_conversations_and_follow_ups_without_a_new_lookup(setup, monkeypatch):  # noqa: F811
    monkeypatch.setattr(runner, "cases", lambda name: CASES)
    monkeypatch.setattr(runner, "units", lambda name: UNITS)
    evaluator = setup()
    evaluator.model_for = lambda alias: FunctionModel(remembers, model_name="scripted")
    asyncio.run(evaluator.queue([ITEM]))
    runs = score.load(setup.raw)
    assert score.problems(runs) == []
    text = score.render(runs, None)
    name = next(iter(runs)).removesuffix(".jsonl")
    assert "### Conversations (H6)" in text
    assert f"| `{name}` | v1 | 70b | 3/3 | 1/1 | 2/2 | none |" in text
    assert f"| `{name}` | v1 | 70b | 1 | 3/3 (100.0 %) | none |" in text
    written = next(iter(runs.values()))
    found = score.problems({f"{name}.jsonl": [{k: v for k, v in written[0].items() if k != "conversation"}]})
    assert any("without its conversation id" in line for line in found)


def test_a_full_conversations_run_is_every_turn_of_every_conversation():
    assert score.golden_size("conversations") == sum(len(talk["turns"]) for talk in TALKS) == 30


def test_a_follow_up_that_looks_the_place_up_again_is_right_but_not_counted_as_reused(setup, monkeypatch):  # noqa: F811
    monkeypatch.setattr(runner, "cases", lambda name: CASES)
    monkeypatch.setattr(runner, "units", lambda name: UNITS)
    evaluator = setup()
    evaluator.model_for = lambda alias: FunctionModel(remembers, model_name="scripted")
    asyncio.run(evaluator.queue([ITEM]))
    [(file, written)] = score.load(setup.raw).items()
    lookup = {"name": "find_zone", "arguments": {"place": "Johor Bahru"}, "status": "ok", "bytes": 40}
    relooked = [row | {"tool_calls": [lookup, *row["tool_calls"]]} if row["case"] == "jb-ms-t2" else row
                for row in written]
    assert score.problems({file: relooked}) == []
    assert score.conversation_rows("r", relooked)[3:6] == ["3/3", "1/1", "1/2"]
    assert score.conversation_rows("r", written)[3:6] == ["3/3", "1/1", "2/2"]
