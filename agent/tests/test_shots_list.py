"""docs/submission/SHOTS.md: every trace id it sends someone to is one of ours, and every file name fits the file drop."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SHOTS = ROOT / "docs" / "submission" / "SHOTS.md"


def test_every_trace_id_in_the_shot_list_is_in_a_committed_result_file():
    text = SHOTS.read_text(encoding="utf-8")
    ids = set(re.findall(r"\b[0-9a-f]{32}\b", text))
    known = "".join(file.read_text(encoding="utf-8") for file in (ROOT / "eval" / "results").glob("*.jsonl"))
    assert ids, "the shot list names no trace"
    assert {trace for trace in ids if f'"trace_id": "{trace}"' not in known} == set()


def test_shot_files_are_named_for_the_drop_and_between_eight_and_twelve():
    names = re.findall(r"`(masuk-waktu-shot-[a-z0-9-]+\.png)`", SHOTS.read_text(encoding="utf-8"))
    assert 8 <= len(names) <= 12 and len(set(names)) == len(names)
