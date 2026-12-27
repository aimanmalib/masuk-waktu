"""The stage export: which run is replayed, pending versions, spans read back from Sentry, and the fallback."""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from eval import export_stage  # noqa: E402
from eval.export_stage import build, pace, picked, spec, stage_alias, steps_from_result, trimmed  # noqa: E402


def row(run: str, version: str = "v1", case: str = "jb-maghrib-en", zone: str = "JHR01", correct: bool = False):
    alias = stage_alias(version)
    return {
        "run": run, "case": case, "set": "golden", "version": version, "alias": alias, "repeat": 1, "lang": "en",
        "question": "q", "asked_at": "2026-12-16T10:00:00+00:00", "trace_id": f"t-{run}", "answer": "Maghrib is at 18:58.",
        "tool_calls": [{"name": "get_prayer_times", "arguments": {"zone": zone, "period": "today"}, "status": "OK!",
                        "bytes": 371}],
        "expected": {"expect": "answer", "zone": "JHR02", "prayer": "maghrib", "date": "2026-12-16", "time": "19:03"},
        "correct": correct, "failure": "ok" if correct else "wrong_zone_valid", "error": None, "input_tokens": 940,
        "output_tokens": 50, "neurons": 40.0, "model_calls": 2, "latency_ms": 2000,
    }


def runs(*rows):
    return {f"{r['run']}.jsonl": [r] for r in rows}


def test_the_newest_run_of_the_stage_model_is_replayed():
    alias = stage_alias("v1")
    old, new = row(f"v1-{alias}-202612160000"), row(f"v1-{alias}-202612170000")
    other = {**row(f"v1-zz-202612180000"), "alias": "zz"}
    assert picked(runs(old, new, other), "v1", "jb-maghrib-en")["run"] == new["run"]
    assert picked(runs(old), "v2", "jb-maghrib-en") is None


def test_a_pinned_run_is_replayed_instead_of_a_newer_one_and_never_replaced():
    case, name = "langkawi-maghrib-en", spec()["pinned"]["langkawi-maghrib-en"]["v1"]
    pinned, newer = row(name, case=case), row(f"v1-{stage_alias('v1')}-202712310000", case=case)
    assert picked(runs(pinned, newer), "v1", case)["run"] == name
    assert picked(runs(newer), "v1", case) is None


def test_the_langkawi_pair_on_the_stage_is_the_pair_the_write_up_quotes():
    post = (ROOT / "docs" / "submission" / "POST.md").read_text(encoding="utf-8")
    cases = {c["id"]: c for c in json.loads((ROOT / spec()["out"]).read_text(encoding="utf-8"))["cases"]}
    assert list(cases)[0] == "jb-maghrib-en"  # the home page replays the first case
    for case_id in spec()["pinned"]:
        if case_id == "_about":
            continue
        v1 = cases[case_id]["runs"][0]
        assert v1["traceId"] in post and v1["answer"] in post
        assert v1["source"] == "sentry" and {s["reply"] for s in v1["steps"] if s["kind"] == "tool"} == {"NO_RECORD!"}
        assert v1["madeUp"] is (v1["answerTime"] is not None)


def test_an_empty_reply_is_shown_while_its_span_stays_ok(tmp_path):
    first = row(f"v1-{stage_alias('v1')}-202612160000", zone="LDK01")
    first["tool_calls"][0]["status"] = "NO_RECORD!"
    span = {"span.op": "gen_ai.execute_tool", "span.status": "ok", "span.duration": 1.5, "precise.start_ts": 2.0,
            "gen_ai.tool.name": "get_prayer_times", "gen_ai.tool.input": '{"zone": "LDK01"}',
            "gen_ai.tool.output": '{"status": "NO_RECORD!"}'}
    (tmp_path / f"{first['trace_id']}.json").write_text(json.dumps({"spans": [trimmed(span)]}))
    run = build(runs(first), tmp_path)["cases"][0]["runs"][0]
    assert run["steps"][0]["ok"] is True and run["steps"][0]["reply"] == "NO_RECORD!"
    assert run["madeUp"] is True and run["zoneName"] is None
    assert steps_from_result(first)[1]["reply"] == "NO_RECORD!"


def test_a_version_without_a_run_is_pending_and_never_filled_in(tmp_path):
    out = build(runs(row(f"v1-{stage_alias('v1')}-202612160000")), tmp_path)
    case = out["cases"][0]
    assert case["truth"] == {"zone": "JHR02", "zoneName": "Johor Bahru, Kota Tinggi, Mersing, Kulai",
                             "time": "19:03", "date": "2026-12-16"}
    v1, *rest = case["runs"]
    assert v1["zone"] == "JHR01" and v1["zoneName"] == "Pulau Aur dan Pulau Pemanggil" and v1["answerTime"] == "18:58"
    assert v1["source"] == "result"
    assert all(r == {"version": r["version"], "alias": stage_alias(r["version"]), "pending": True} for r in rest)
    assert [t.get("pending", False) for t in out["table"]] == [False, True, True]
    assert out["table"][0]["accuracy"] == 0.0


def test_spans_from_sentry_become_steps_and_http_spans_are_dropped(tmp_path):
    first = row(f"v1-{stage_alias('v1')}-202612160000")
    spans = [
        {"span.op": "gen_ai.chat", "span.status": "ok", "span.duration": 1500.04, "precise.start_ts": 1.0,
         "gen_ai.usage.input_tokens": 366, "gen_ai.usage.output_tokens": 33, "gen_ai.request.model": "m"},
        {"span.op": "gen_ai.execute_tool", "span.status": "ok", "span.duration": 1.5, "precise.start_ts": 2.0,
         "gen_ai.tool.name": "get_prayer_times", "gen_ai.tool.input": '{"zone": "JHR01"}', "gen_ai.tool.output": '{"status": "OK!"}'},
    ]
    (tmp_path / f"{first['trace_id']}.json").write_text(json.dumps({"spans": [trimmed(s) for s in spans]}))
    steps = build(runs(first), tmp_path)["cases"][0]["runs"][0]["steps"]
    assert [s["kind"] for s in steps] == ["chat", "tool"]
    assert steps[0]["ms"] == 1500.0 and steps[0]["tokensIn"] == 366
    assert steps[1]["args"] == {"zone": "JHR01"} and steps[1]["bytes"] == 17
    assert steps[1]["reply"] is None
    assert steps[1]["paceMs"] == spec()["replay"]["min_ms"]
    assert "description" not in trimmed(spans[0])


def test_without_a_trace_the_steps_come_from_the_result_file():
    steps = steps_from_result(row("x"))
    assert [s["kind"] for s in steps] == ["chat", "tool", "chat"]
    assert steps[1]["bytes"] == 371 and steps[0]["ms"] is None


def test_replay_pace_is_clamped():
    replay = spec()["replay"]
    assert pace(None) == replay["min_ms"] and pace(10**6) == replay["max_ms"]


def test_the_committed_stage_file_is_what_the_export_writes():
    assert export_stage.main(["--check"]) == 0


def test_each_run_is_judged_against_jakim_on_its_own_day(tmp_path):
    v1 = row(f"v1-{stage_alias('v1')}-202612160000")
    v2 = {**row(f"v2-{stage_alias('v2')}-202612180000", version="v2", zone="JHR02", correct=True),
          "answer": "Maghrib is at 19:04.",
          "expected": {"expect": "answer", "zone": "JHR02", "prayer": "maghrib", "date": "2026-12-18", "time": "19:04"}}
    case = build(runs(v1, v2), tmp_path)["cases"][0]
    first, second, _ = case["runs"]
    assert first["truth"]["time"] == "19:03" and first["truth"]["date"] == "2026-12-16"
    assert second["truth"] == {"zone": "JHR02", "zoneName": "Johor Bahru, Kota Tinggi, Mersing, Kulai",
                               "time": "19:04", "date": "2026-12-18"}
    assert second["answerTime"] == second["truth"]["time"]


def test_questions_without_an_answer_are_counted_apart_from_the_golden_set():
    def special(run: str, version: str, expect: str, answer: str | None, failure: str):
        return {**row(run, version), "set": "special", "expected": {"expect": expect}, "answer": answer, "failure": failure}

    counted = export_stage.no_answer(runs(
        special("a", "v2", "ask", "Isha is at 19:15.", "clarify_missed"), special("b", "v2", "answer", "It is 16:36.", "ok"),
        row("c", "v2"), special("d", "v3", "decline", "I only cover Malaysia.", "ok"), special("e", "v3", "ask", None, "error"),
    ))
    assert counted["v2"] == {"asked": 1, "gaveTime": 1, "errors": 0}
    assert counted["v3"] == {"asked": 2, "gaveTime": 0, "errors": 1}
