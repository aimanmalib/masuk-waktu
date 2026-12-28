"""The evaluator's side of the canary: today's truth, one row and one verdict span per question, the site's own rate
limit, and a section written from finished days only."""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import httpx
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from eval import canary  # noqa: E402
from masuk_waktu.budget import neurons  # noqa: E402
from masuk_waktu.canary import Tickets  # noqa: E402
from masuk_waktu.settings import CONFIG_DIR, config  # noqa: E402

CASE = "jb-maghrib-en"


@pytest.fixture
def spec(monkeypatch):
    """One case that the recorded JAKIM answers cover."""
    small = canary.spec() | {"cases": [CASE], "rate_retries": 1}
    monkeypatch.setattr(canary, "spec", lambda: small)
    return small


@pytest.fixture
def jakim_day(jakim):
    """The recorded week of JHR02, with the clock on its first day."""
    first = jakim.fetch("JHR02", "week").days[0]
    jakim.clock = first.times["fajr"].timestamp
    return jakim, f"{first.times['maghrib']:%H:%M}", first.day


def site(replies, slept=None):
    """The public site: healthy, then one of `replies` per question. Remembers what it was asked."""
    asked, left = [], list(replies)

    def handler(request):
        if request.url.path == "/api/healthz":
            return httpx.Response(200, json={"ok": True, "agent": {"release": "masuk-waktu@3.0.0", "model": "70b"}})
        asked.append(json.loads(request.content))
        status, body = left.pop(0)
        return httpx.Response(status, json=body)

    client = httpx.Client(base_url="https://site.invalid", transport=httpx.MockTransport(handler))
    slept = [] if slept is None else slept
    return canary.Site(client, sleep=slept.append, clock=lambda: 0.0), asked, slept


def reply(text, zone="JHR02"):
    call = {"name": "get_prayer_times", "arguments": {"zone": zone}, "status": "OK!", "error": None}
    return 200, {"answer": text, "trace_id": "b" * 32, "happened": {"tool_calls": [call], "neurons": 80.0}}


def ask(one_site, jakim, tmp_path, outbox):
    sentry = {"dsn": "https://public@example.invalid/1", "transport": outbox}
    return canary.ask_all(one_site, Tickets(tmp_path / "ledger.sqlite"), jakim, tmp_path, sentry)


@pytest.mark.parametrize("zone, failure", [("JHR02", "ok"), ("JHR01", "wrong_zone_valid")])
def test_the_verdict_is_on_the_root_span_in_the_canary_environment(spec, jakim_day, tmp_path, outbox, zone, failure):
    jakim, time, day = jakim_day
    one_site, asked, _ = site([reply(f"Maghrib is at {time}.", zone)])
    [row] = ask(one_site, jakim, tmp_path, outbox)
    assert (row["correct"], row["failure"]) == (failure == "ok", failure)
    assert row["expected"] == {"zone": "JHR02", "prayer": "maghrib", "date": day.isoformat(), "time": time}
    [root] = [span for span in outbox.spans() if span["attributes"]["sentry.op"] == config("canary")["span"]["op"]]
    assert root["trace_id"] == row["trace_id"] and not root.get("parent_span_id")
    attributes = root["attributes"]
    assert (attributes["eval.correct"], attributes["eval.failure"]) == (failure == "ok", failure)
    assert (attributes["sentry.environment"], attributes["sentry.op"]) == ("canary", config("canary")["span"]["op"])
    assert attributes["sentry.release"] == "masuk-waktu@3.0.0"
    assert row["joined"] is False, "this reply names another trace"
    ticket = Tickets(tmp_path / "ledger.sqlite").take(asked[0]["conversation_id"])
    assert ticket["sentry-trace"].startswith(row["trace_id"])


def test_yesterdays_time_is_wrong_today(spec, jakim_day, tmp_path, outbox):
    jakim, today, _ = jakim_day
    other = next(f"{d.times['maghrib']:%H:%M}" for d in jakim.fetch("JHR02", "week").days
                 if f"{d.times['maghrib']:%H:%M}" != today)
    one_site, _, _ = site([reply(f"Maghrib is at {other}.")])
    [row] = ask(one_site, jakim, tmp_path, outbox)
    assert row["failure"] == "wrong_date"


def test_a_question_already_asked_today_is_not_asked_again(spec, jakim_day, tmp_path, outbox):
    jakim, time, _ = jakim_day
    one_site, asked, _ = site([reply(time)])
    first = ask(one_site, jakim, tmp_path, outbox)
    assert ask(one_site, jakim, tmp_path, outbox) == first and len(asked) == 1


def test_the_sites_rate_limit_is_waited_out_and_not_scored(spec, jakim_day, tmp_path, outbox):
    jakim, time, _ = jakim_day
    one_site, asked, slept = site([(429, {"error": "rate", "retry_after": 7}), reply(time)])
    [row] = ask(one_site, jakim, tmp_path, outbox)
    assert row["correct"] and slept == [8.0] and len({question["conversation_id"] for question in asked}) == 2


def test_the_asker_keeps_to_the_visitor_limit():
    one_site, _, slept = site([])
    limit = config("limits")["rate_limit"]
    for _ in range(limit["requests"]):
        one_site.wait_turn()
    assert slept == []
    one_site.wait_turn()
    assert slept == [limit["window_minutes"] * 60 + 1]


def test_a_refused_question_is_an_error(spec, jakim_day, tmp_path, outbox):
    one_site, _, _ = site([(503, {"error": "budget"})])
    [row] = ask(one_site, jakim_day[0], tmp_path, outbox)
    assert (row["failure"], row["error"]) == ("error", "budget")


def test_only_finished_days_are_kept_and_never_changed(spec, tmp_path):
    raw, results = tmp_path / "raw", tmp_path / "results"
    raw.mkdir()
    (raw / "canary-20261223.jsonl").write_text(json.dumps({"case": CASE}) + "\n")
    (raw / "canary-20261224.jsonl").write_text(json.dumps({"case": "another"}) + "\n")
    assert [file.name for file in canary.promote(raw, results)] == ["canary-20261223.jsonl"]
    assert canary.promote(raw, results) == []
    (raw / "canary-20261223.jsonl").write_text(json.dumps({"case": CASE, "correct": True}) + "\n")
    with pytest.raises(SystemExit):
        canary.promote(raw, results)


def test_the_section_counts_days_and_right_answers():
    row = {"lang": "ms", "release": "r", "correct": True, "failure": "ok", "seconds": 2.0, "joined": True, "error": None, "neurons": 80.0}
    text = canary.render({"canary-20261223": [row, row | {"correct": False, "failure": "error", "error": "budget"}], "canary-20261224": [row]})
    assert "Days: 2. Right answers: 2 of 3." in text
    assert "| 2026-12-23 | r | 1/2 | error 1 | 2 / 0 | 2.0 / 2.0 | 2/2 | 1 | 160.0 |" in text
    assert "Since JAKIM" not in text


def test_the_days_since_jakims_week_failed_are_counted_apart(monkeypatch):
    row = {"correct": True, "failure": "ok", "error": None, "seconds": 4.0, "joined": True, "neurons": 80.0, "lang": "en",
           "release": "masuk-waktu@3.2.0"}
    monkeypatch.setattr(canary, "spec", lambda: {"cases": ["a"], "raw_prefix": "canary-", "reads_since": "2026-12-25"})
    text = canary.render({"canary-20261224": [row | {"correct": False}], "canary-20261225": [row], "canary-20261226": [row, row]})
    assert "(2026-12-25): 3 of 3." in text


def test_the_configured_questions_are_known_and_fit_the_cap():
    cases, names = canary.golden(), canary.spec()["cases"]
    assert len(set(names)) == len(names) == len({cases[name]["expected_zone"] for name in names})
    assert {cases[name]["lang"] for name in names} == {"ms", "en"}
    limits = json.loads((CONFIG_DIR / "limits.json").read_text(encoding="utf-8"))  # the live file, not the test caps
    reserve = neurons(config("agent")["demo"]["model"], 0, config("agent")["max_tokens"])  # the guard keeps this free
    assert len(names) * canary.spec()["neurons_per_question"] + reserve <= limits["daily_neurons"]["canary"]


def test_committed_section_is_current():
    assert canary.main(["--check"]) == 0


@pytest.mark.parametrize("queue_status", [0, 3])
def test_the_daily_job_runs_the_canary_even_after_a_failed_queue(tmp_path, queue_status):
    (tmp_path / "scripts").mkdir()
    shutil.copy(ROOT / "scripts" / "eval_daily.sh", tmp_path / "scripts")
    (tmp_path / "keys").mkdir()
    for name in ("sentry.env", "cloudflare.env"):
        (tmp_path / "keys" / name).write_text("")
    uv = tmp_path / "uv"
    uv.write_text(f'#!/bin/sh\necho "$@" >> "{tmp_path}/calls"\ncase "$*" in *eval.run*) exit {queue_status};; esac\n')
    flock = tmp_path / "bin" / "flock"  # macOS has none; the stand-in also shows that the job asks for its lock
    flock.parent.mkdir()
    flock.write_text(f'#!/bin/sh\nprintf "%s\\n" "$*" >> "{tmp_path}/locks"\n')
    for stand_in in (uv, flock):
        stand_in.chmod(0o755)
    path = f"{flock.parent}{os.pathsep}{os.environ['PATH']}"
    environment = os.environ | {"PATH": path, "UV": str(uv), "MASUK_WAKTU_KEYS": str(tmp_path / "keys")}
    done = subprocess.run(["bash", tmp_path / "scripts" / "eval_daily.sh"], env=environment, capture_output=True, text=True)
    assert done.returncode == queue_status, done.stderr
    assert (tmp_path / "locks").read_text() == "-n 9\n"
    calls = (tmp_path / "calls").read_text().splitlines()
    assert [call.split()[-1] for call in calls] == ["eval.run", "eval.canary"]
