"""docs/submission/SHOTS.md: every trace id it sends someone to is one of ours, and every file name fits the file drop."""

import json
import re
from collections import Counter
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
    """Numbered shots are the set for the write-up. The `jg`, `jk2` and `jk4` ones are later takes, pieces of those. A picture that
    design/post-shots.json cuts from other captures only is nothing to take, so it does not count."""
    cuts = json.loads((ROOT / "design" / "post-shots.json").read_text(encoding="utf-8"))["shots"]
    composed = {name for name, shot in cuts.items() if all(panel.get("source", name) != name for panel in shot["panels"])}
    names = re.findall(r"`(masuk-waktu-shot-[a-z0-9-]+\.png)`", SHOTS.read_text(encoding="utf-8"))
    jg, jk2, jk4 = ([name for name in names if name.startswith(f"masuk-waktu-shot-{take}-")] for take in ("jg", "jk2", "jk4"))
    assert len(set(names)) == len(names)
    to_take = set(names) - set(jg) - set(jk2) - set(jk4) - composed
    assert 8 <= len(to_take) <= 12 and len(jg) == 3 and len(jk2) == 4 and len(jk4) == 1


def test_the_counts_expected_of_the_experiment_are_those_of_the_committed_answers():
    """The capture was compared with this table by eye, so the table itself must be right: every row, and no row missing."""
    verdict = {"said so": "ok", "made up": "made_up_time", "error": "error"}
    lines = re.findall(r"^\| (released|malay-prompt|malay-reply) \| (en|ms) \| (\w+) \| (\d+) \|$", SHOTS.read_text(encoding="utf-8"), re.MULTILINE)
    answers = [json.loads(line) for file in (ROOT / "eval" / "results" / "empty").glob("*.jsonl")
               for line in file.read_text(encoding="utf-8").splitlines()]
    counted = Counter((row["arm"], row["lang"], verdict[row["outcome"]]) for row in answers)
    assert len(lines) == 10
    assert {(arm, lang, end): int(count) for arm, lang, end, count in lines} == dict(counted)
