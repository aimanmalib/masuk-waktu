"""docs/submission/SHOTS.md: every trace id it sends someone to is one of ours, and every file name fits the file drop."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SHOTS = ROOT / "docs" / "submission" / "SHOTS.md"


def test_every_trace_id_in_the_shot_list_is_in_a_committed_result_file():
    text = SHOTS.read_text(encoding="utf-8")
    ids = set(re.findall(r"(?<!/share/issue/)\b[0-9a-f]{32}\b", text))  # a share address is not a trace
    known = "".join(file.read_text(encoding="utf-8") for file in (*(ROOT / "eval" / "results").glob("*.jsonl"), *(ROOT / "eval" / "live").rglob("*.json")))
    assert ids, "the shot list names no trace"
    assert {trace for trace in ids if f'"{trace}"' not in known} == set()


def test_shot_files_are_named_for_the_drop_and_between_eight_and_twelve():
    """Numbered shots are the set for the write-up. The `jg` ones are later takes: each may only stand in for one of those."""
    names = re.findall(r"`(masuk-waktu-shot-[a-z0-9-]+\.png)`", SHOTS.read_text(encoding="utf-8"))
    later = [name for name in names if name.startswith("masuk-waktu-shot-jg-")]
    assert len(set(names)) == len(names)
    assert 8 <= len(names) - len(later) <= 12 and len(later) == 3
