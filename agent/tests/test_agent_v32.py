"""Version 3.2 offline: only a place the visitor wrote is looked up, a place that is not one zone ends the run with the
fixed question back from agent/config/answers.json, and a repeated tool call is not run again."""

import asyncio
import re

import pytest

from masuk_waktu.agent import PrayerAgent
from masuk_waktu.asking import accepts, sentence, zones_in
from masuk_waktu.conversations import Conversation
from masuk_waktu.grounding import clock_times
from masuk_waktu.language import detect
from masuk_waktu.observability import release, traced_run
from masuk_waktu.run import Run
from masuk_waktu.scope import allowed, asks_for_place
from masuk_waktu.settings import config
from masuk_waktu.zones import zones
from test_agent_v3 import jakim, maghrib, script, text, tool  # noqa: F401 (jakim is a fixture)

WORDS = config("answers")["ask_back"]
CODE = re.compile(r"\b[A-Z]{3}\d{2}\b")
SELANGOR = [code for code, zone in zones().items() if zone["state"] == "Selangor"]


def ask(model, budget, jakim, question, talk=None, version="v3.2", run=None):  # noqa: F811
    async def go():
        with traced_run(version, "70b", {"eval.case": "v32-test"}):
            return await PrayerAgent(version, budget, jakim=jakim, model=model).ask(question, run or Run(), talk)

    return asyncio.run(go())


def listed(codes, lang):
    return WORDS["zones"][lang].replace("{zones}", WORDS["zone_separator"].join(zones()[code]["text"] for code in codes))


@pytest.mark.parametrize("question, lang", [
    ("Subuh di Selangor esok pukul berapa?", "ms"), ("When is Isha in Selangor today?", "en"),
])
def test_a_town_nobody_named_is_not_looked_up_and_the_states_zones_are_asked_about(outbox, budget, jakim, question, lang):  # noqa: F811
    model = script(tool("find_zone", place="Gombak"), tool("get_prayer_times", zone="SGR01", date="2026-12-16"),
                   text("Isha in Gombak is at 20:21."))
    run = ask(model, budget, jakim, question)
    assert run.answer == listed(SELANGOR, lang)
    assert [(call.name, call.status) for call in run.tool_calls] == [("find_zone", "not_named")]
    assert run.model_calls == 1 and len(model.seen) == 1  # the question back cost no second model call
    assert (run.zone, run.day, clock_times(run.answer), CODE.search(run.answer)) == (None, None, [], None)
    assert outbox.events() == []  # a question back is not a failure


def test_a_whole_state_looked_up_ends_with_the_question_back(budget, jakim):  # noqa: F811
    model = script(tool("find_zone", place="Selangor"), tool("get_prayer_times", zone="SGR01", date="2026-12-16"))
    run = ask(model, budget, jakim, "When is Isha in Selangor today?")
    assert run.answer == listed(SELANGOR, "en") and [call.status for call in run.tool_calls] == ["ambiguous"]


@pytest.mark.parametrize("question, lang", [("What time is Maghrib today?", "en"), ("Subuh esok pukul berapa?", "ms")])
def test_no_place_gets_the_general_question_back_however_the_model_tries(budget, jakim, question, lang):  # noqa: F811
    asked = ask(script(text("Which city are you in? For example Kuala Lumpur.")), budget, jakim, question)
    guessed = ask(script(tool("find_zone", place="Kuala Lumpur"), text("Maghrib is at 19:20.")), budget, jakim, question)
    assert asked.answer == guessed.answer == WORDS["no_place"][lang]
    assert (asked.tool_calls, [call.status for call in guessed.tool_calls]) == ([], ["not_named"])


def test_a_decline_without_a_tool_keeps_the_models_words(budget, jakim):  # noqa: F811
    words = "London is not in Malaysia, so I can't provide prayer times for it."
    assert ask(script(text(words)), budget, jakim, "What time is Fajr in London tomorrow?").answer == words


def test_a_place_jakim_does_not_have_is_declined_and_asked_about(budget, jakim):  # noqa: F811
    run = ask(script(tool("find_zone", place="Qwxzv")), budget, jakim, "When is Maghrib in Qwxzv today?")
    assert run.answer == WORDS["not_found"]["en"] and allowed(run.answer)
    near = ask(script(tool("find_zone", place="Kluanx")), budget, jakim, "Bila Maghrib di Kluanx hari ini?").answer
    close = WORDS["zone_separator"].join(zones()[code]["text"] for code in ("JHR03", "SGR03", "WLY02"))
    assert near == WORDS["near"]["ms"].replace("{zones}", close) and allowed(near)


@pytest.mark.parametrize("question, place, code", [
    ("maghrib kat jb pukul brape?", "Johor Bahru", "JHR02"),
    ("isha time in kk today?", "Kota Kinabalu", "SBH07"),
    ("asar kl esok jam brape", "Kuala Lumpur", "WLY01"),
    ("Nak tahu Isyak time dekat Shah Alam tonight", "Shah Alam", "SGR01"),
])
def test_short_spellings_still_find_their_zone(question, place, code):
    assert accepts(place, (question,)) and code in zones()


@pytest.mark.parametrize("place", ["Gombak", "Kuala Lumpur", "SGR01", "", "Johor"])
def test_a_place_the_question_does_not_lead_to_is_refused(place):
    assert not accepts(place, ("Subuh di Selangor esok pukul berapa?",))


@pytest.mark.parametrize("place", ["belum", "Belum", "Temengor", "PRK04"])
def test_an_everyday_word_that_is_also_a_place_is_not_looked_up(budget, jakim, place):  # noqa: F811
    model = script(tool("find_zone", place=place), tool("get_prayer_times", zone="PRK04", date="2026-12-16"), text("Asar 16:30."))
    run = ask(model, budget, jakim, "Dah masuk waktu Asar ke belum?")
    assert run.answer == WORDS["no_place"]["ms"] and clock_times(run.answer) == []
    assert [call.status for call in run.tool_calls] == ["not_named"]


@pytest.mark.parametrize("said", ["Pukul berapa Asar di Belum hari ini?", "When is Asr in Belum today?", "Belum", "Asar kat Temengor?"])
def test_belum_the_place_is_still_found(budget, jakim, said):  # noqa: F811
    assert accepts("Belum", (said,)) and accepts("Belum", (said, "Dah masuk waktu Asar ke belum?"))
    run = ask(script(tool("find_zone", place="Belum"), text("Belum.")), budget, jakim, said)
    assert [call.status for call in run.tool_calls] == ["found"]


def test_jb_is_answered_from_jakim(budget, jakim):  # noqa: F811
    time = maghrib(jakim)
    model = script(tool("find_zone", place="Johor Bahru"), tool("get_prayer_times", zone="JHR02", date="2026-12-16"),
                   text(f"Maghrib kat Johor Bahru pukul {time}."))
    run = ask(model, budget, jakim, "maghrib kat jb pukul brape?")
    assert (run.answer, run.zone, run.ask_back) == (f"Maghrib kat Johor Bahru pukul {time}.", "JHR02", None)


def test_a_follow_up_needs_no_new_lookup_and_may_name_the_earlier_place(budget, jakim):  # noqa: F811
    talk = Conversation()
    ask(script(tool("find_zone", place="Johor Bahru"), tool("get_prayer_times", zone="JHR02", date="2026-12-16"),
               text(f"Maghrib in Johor Bahru is at {maghrib(jakim)}.")), budget, jakim, "Maghrib in Johor Bahru today?", talk)
    later = f"And tomorrow it is {maghrib(jakim, 'week', 1)}."
    run = ask(script(tool("get_prayer_times", zone="JHR02", date="2026-12-17"), text(later)), budget, jakim, "And tomorrow?", talk)
    assert run.answer == later and [call.name for call in run.tool_calls] == ["get_prayer_times"]
    again = ask(script(tool("find_zone", place="Johor Bahru"), text("Yes, Johor Bahru.")), budget, jakim, "Same place?", talk)
    assert [call.status for call in again.tool_calls] == ["found"]


def test_the_answer_to_the_question_back_is_looked_up_with_the_first_question_in_view(budget, jakim):  # noqa: F811
    talk = Conversation()
    first = ask(script(tool("find_zone", place="Johor")), budget, jakim, "When is Maghrib in Johor today?", talk)
    assert first.answer == listed(["JHR01", "JHR02", "JHR03", "JHR04"], "en")
    time = maghrib(jakim)
    model = script(tool("find_zone", place="Johor Bahru"), tool("get_prayer_times", zone="JHR02", date="2026-12-16"),
                   text(f"Maghrib in Johor Bahru is at {time}."))
    run = ask(model, budget, jakim, "Johor Bahru", talk)
    assert run.zone == "JHR02" and first.answer in str(model.seen[0])


def test_a_repeated_call_is_not_run_again(budget, jakim):  # noqa: F811
    lookups = []
    model = script(tool("find_zone", place="Johor Bahru"), tool("find_zone", place="Johor Bahru"),
                   tool("get_prayer_times", zone="JHR02", date="2026-12-16"),
                   tool("get_prayer_times", zone="JHR02", date="2026-12-16"), text(f"Maghrib is at {maghrib(jakim)}."))
    jakim.fetch = (lambda fetch: lambda *a, **k: lookups.append(a) or fetch(*a, **k))(jakim.fetch)
    run = ask(model, budget, jakim, "Maghrib in Johor Bahru today?")
    assert [call.status for call in run.tool_calls] == ["found", "repeat", "OK!", "repeat"] and len(lookups) == 1


def test_the_list_is_built_from_the_question_and_empty_means_the_general_sentence():
    assert zones_in(("Subuh di Sabah?",)) == [code for code, zone in zones().items() if zone["state"] == "Sabah"]
    assert zones_in(("Subuh esok?",)) == [] and sentence("zones", "ms", []) == WORDS["no_place"]["ms"]
    assert sentence("near", "en", []) == WORDS["not_found"]["en"]


@pytest.mark.parametrize("lang", ["ms", "en"])
def test_every_question_back_asks_for_a_place_in_its_language_with_no_time_or_code(lang):
    states = {zone["state"] for zone in zones().values()}
    texts = [sentence("zones", lang, [code for code, zone in zones().items() if zone["state"] == state]) for state in states]
    texts += [sentence(kind, lang, ["JHR03"]) for kind in ("near", "not_found", "no_place")]
    for words in texts:
        assert asks_for_place(words) and detect(words) == lang, words
        assert (clock_times(words), CODE.search(words)) == ([], None), words


def test_version_3_2_is_its_own_release_and_the_demo_and_3_1_keeps_its_behaviour(budget, jakim):  # noqa: F811
    assert release("v3.2") == "masuk-waktu@3.2.0" and config("agent")["demo"]["version"] == "v3.2"
    model = script(tool("find_zone", place="Gombak"), text("Which town?"))
    assert [call.status for call in ask(model, budget, jakim, "When is Isha in Selangor today?", version="v3.1").tool_calls] == ["found"]
