"""The recorded answers /api/ask sends when the free allowance is used up: which rows are kept, and that nothing is edited."""

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from eval import export_recorded  # noqa: E402
from eval.export_recorded import build  # noqa: E402
from eval.export_stage import spec  # noqa: E402

RULE = {"version": "v3.2", "defaults": {"en": "jb"}}


def row(case: str = "jb", question: str = "Maghrib in JB?", at: str = "2026-12-25T02:00:00+00:00", **changes):
    return {"case": case, "lang": "en", "version": "v3.2", "question": question, "asked_at": at, "trace_id": f"t-{at}",
            "answer": "It is 19:07.", "correct": True,
            "tool_calls": [{"name": "find_zone", "arguments": {"place": "JB"}, "status": "found", "bytes": 161}],
            "expected": {"zone": "JHR02", "prayer": "maghrib", "date": at[:10], "time": "19:07"}} | changes


def kept(*rows):
    return [recording["case"] for recording in build([row(), *rows], RULE)["recordings"]]


def test_only_right_answers_of_the_live_version_that_stand_alone_are_kept():
    assert kept(row("wrong", "a", correct=False), row("older", "b", version="v3"),
                row("no-time", "c", expected={"expect": "ask"}), row("ipoh-t2", "d", conversation="ipoh")) == ["jb"]
    assert kept(row("ipoh-t1", "e", conversation="ipoh")) == ["ipoh-t1", "jb"]


def test_the_newest_answer_to_a_question_wins_and_the_default_follows_it():
    canary = row("jb-canary", at="2026-12-28T00:10:20+00:00", release="masuk-waktu@3.2.0",
                 tool_calls=[{"name": "find_zone", "arguments": {}, "status": "found", "payload_bytes": 9, "ms": 1}])
    del canary["version"]
    for rows in ([row(), canary], [canary, row()]):
        found = build(rows, RULE)
        assert [r["traceId"] for r in found["recordings"]] == [canary["trace_id"]]
        assert found["defaults"] == {"en": "jb-canary"}
        assert found["recordings"][0]["steps"][0] == {"name": "find_zone", "arguments": {}, "status": "found", "bytes": 9, "ms": 1}


def test_a_default_without_a_right_answer_stops_the_export():
    with pytest.raises(ValueError, match="jb"):
        build([row(correct=False)], RULE)


def test_the_committed_file_is_what_the_export_writes_with_the_rows_own_words():
    assert export_recorded.main(["--check"]) == 0
    rule = spec()["recorded"]
    rows = {r["trace_id"]: r for name in rule["files"] for r in map(json.loads, (ROOT / name).read_text(encoding="utf-8").splitlines())}
    for recording in json.loads((ROOT / rule["out"]).read_text(encoding="utf-8"))["recordings"]:
        source = rows[recording["traceId"]]
        assert (recording["question"], recording["answer"], recording["askedAt"]) == (source["question"], source["answer"], source["asked_at"])
        assert recording["time"] in recording["answer"]
