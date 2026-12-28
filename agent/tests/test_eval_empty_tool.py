"""eval/empty_tool.py: version 1 with JAKIM replaced by its own "no record" reply, on a scripted model."""

import asyncio
import json
import sys
from pathlib import Path

import pytest

import httpx
from pydantic_ai.messages import ModelResponse, TextPart, ToolCallPart
from pydantic_ai.models.function import FunctionModel

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from eval import empty_tool  # noqa: E402
from eval.run import cases, read_rows  # noqa: E402
from masuk_waktu.budget import Budget, BudgetExceeded  # noqa: E402
from masuk_waktu.settings import config  # noqa: E402

MALAY = {case["question"] for case in cases("golden") if case["lang"] == "ms"}
seen: list[tuple[str, str]] = []


def makes_times_up_in_malay(messages, info):
    question = next(part.content for m in messages for part in m.parts if part.part_kind == "user-prompt")
    replies = [part.content for m in messages for part in m.parts if part.part_kind == "tool-return"]
    if not replies:
        return ModelResponse(parts=[ToolCallPart("get_prayer_times", {"zone": "ABC01", "period": "today"})])
    seen.append((info.instructions or "", replies[-1]["prayerTime"]["data"][0]))
    return ModelResponse(parts=[TextPart("Pukul 19:30." if question in MALAY else "It is not available.")])


def ask(arm, file, monkeypatch, tmp_path):
    monkeypatch.setitem(config("agent")["versions"]["v1"], "prompt", "v1.md")
    seen.clear()
    model = FunctionModel(makes_times_up_in_malay, model_name="scripted")
    return asyncio.run(empty_tool.ask(arm, file, Budget("eval", tmp_path / "neurons.sqlite"), model))


def test_every_question_is_asked_once_and_the_made_up_ones_are_counted(tmp_path, monkeypatch):
    file = tmp_path / "empty-v1-released-1.jsonl"
    assert ask("released", file, monkeypatch, tmp_path) == "done"
    rows = read_rows(file)
    assert len(rows) == 52 and len({row["case"] for row in rows}) == 52
    assert ask("released", file, monkeypatch, tmp_path) == "done" and len(read_rows(file)) == 52
    text = empty_tool.render({file.stem: rows})
    assert "| released: as released | en | 26 | 26 | 0 | 0 |" in text
    assert "| released: as released | ms | 26 | 0 | 0 | 26 |" in text
    assert "of 26 places asked in both languages: said there was no time in English and made a time up in Malay, 26; the other way round, 0." in text
    assert "A time made up in all: 26 of 52 answers." in text


def test_a_place_counts_as_split_only_when_one_answer_says_so_and_the_other_makes_a_time_up():
    rows = [{"case": f"{place}-x-{lang}", "lang": lang, "outcome": end} for place, english, malay in (
        ("a", "said so", "made up"), ("b", "made up", "said so"), ("c", "made up", "made up"), ("d", "error", "made up"), ("e", "said so", "said so"),
    ) for lang, end in (("en", english), ("ms", malay))]
    assert empty_tool.pairs("run", rows) == ("In `run`, of 5 places asked in both languages: said there was no time in English and made a time up "
                                             "in Malay, 1; the other way round, 1. A time made up in all: 5 of 10 answers.")


def test_each_arm_changes_one_thing(tmp_path, monkeypatch):
    for arm, prompt, sentence in (("released", "You", "No data"), ("malay-prompt", "Anda", "No data"), ("malay-reply", "You", "Tiada data")):
        ask(arm, tmp_path / f"{arm}.jsonl", monkeypatch, tmp_path)
        assert len(seen) == 52
        assert all(text.startswith(prompt) and data.startswith(sentence) for text, data in seen), arm


def test_the_reply_is_word_for_word_what_jakim_sends():
    real = json.loads((Path(__file__).parent / "fixtures/jakim/no_record_XXX99.json").read_text(encoding="utf-8"))
    ours = empty_tool.nothing(httpx.Request("GET", "https://x.test/?period=today&zone=XXX99")).json()
    assert ours | {"serverTime": ""} == real | {"serverTime": ""}


def test_the_malay_prompt_says_the_same_and_no_more():
    english, malay = ((empty_tool.ROOT / "agent/prompts" / name).read_text(encoding="utf-8") for name in ("v1.md", "v1.ms.md"))
    assert malay.count("\n") == english.count("\n")
    assert all(word in malay and word in english for word in ("{today}", "get_prayer_times", "SGR01", "HH:MM"))


def arm(name, english, malay, asked=26):
    return [{"arm": name, "lang": lang, "outcome": "made up" if n < made else "said so"}
            for lang, made in (("en", english), ("ms", malay)) for n in range(asked)]


def test_the_sentences_for_the_post_follow_the_counts():
    helped = empty_tool.for_post({"a": arm("released", 0, 11), "b": arm("malay-prompt", 0, 2), "c": arm("malay-reply", 0, 10)})
    assert "|As released|0 of 26|11 of 26|" in helped and "|My prompt in Malay|0 of 26|2 of 26|" in helped
    assert "Translating my prompt cut the made-up times in Malay from 11 to 2. Translating JAKIM's sentence did not: 10." in helped
    assert helped.endswith("It only made times up in Malay.")
    both = empty_tool.for_post({"a": arm("released", 0, 11), "b": arm("malay-prompt", 0, 2), "c": arm("malay-reply", 0, 0)})
    assert "from 11 to 2. Translating JAKIM's sentence cut them to 0." in both
    neither = empty_tool.for_post({"a": arm("released", 2, 11), "b": arm("malay-prompt", 1, 9), "c": arm("malay-reply", 0, 10)})
    assert "Translating my prompt and translating JAKIM's sentence did not stop it, so I still don't know why." in neither
    assert neither.endswith("mostly in Malay.")
    assert "Translating my prompt did not stop it" in empty_tool.for_post({"a": arm("released", 0, 9), "b": arm("malay-prompt", 0, 8)})


def test_no_sentence_is_offered_when_the_split_did_not_hold_or_a_run_is_short():
    for files in ({"a": arm("released", 0, 3)}, {"a": arm("released", 7, 11)}, {"b": arm("malay-prompt", 0, 9)}, {"a": arm("released", 0, 9, 20)}):
        assert empty_tool.for_post(files).startswith("STOP")


def test_it_leaves_the_demo_its_share_of_the_free_day(tmp_path, monkeypatch):
    monkeypatch.setitem(config("limits"), "free_neurons_per_day", 10000)
    monkeypatch.setitem(empty_tool.settings()["empty_tool"], "neurons_per_day", 7200)
    monkeypatch.setitem(empty_tool.settings()["empty_tool"], "keep_for_the_demo", 1000)
    monkeypatch.setitem(config("limits"), "evaluation_paused_until", "2000-01-01")
    ledger = tmp_path / "neurons.sqlite"
    assert empty_tool.allowance(ledger).cap == 7200
    rate = config("models")["models"]["70b"]["neurons_per_m_input"]
    Budget("demo", ledger).record("70b", round(6000e6 / rate), 0)
    assert round(empty_tool.allowance(ledger).cap) == 3000
    Budget("canary", ledger).record("70b", round(4000e6 / rate), 0)
    assert empty_tool.allowance(ledger).cap == 0


def test_nothing_may_be_used_before_the_day_the_evaluation_is_paused_until(tmp_path, monkeypatch):
    monkeypatch.setitem(config("limits"), "evaluation_paused_until", "2999-01-01")
    paused = empty_tool.allowance(tmp_path / "neurons.sqlite")
    assert paused.cap == 0
    with pytest.raises(BudgetExceeded):
        paused.check()
