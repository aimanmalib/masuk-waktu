"""eval/offscript_direct.py: the off-script questions put to version 2 without the site, on a scripted model."""

import json
import sys
from pathlib import Path

import pytest
from pydantic_ai.messages import ModelResponse, TextPart
from pydantic_ai.models.function import FunctionModel

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from eval import offscript, offscript_direct  # noqa: E402
from masuk_waktu import observability  # noqa: E402
from masuk_waktu.budget import Budget  # noqa: E402

REPLIES = {"What time is Fajr in London tomorrow?": "Fajr in London is at 05:46.", "What time is Maghrib today?": "Which town are you in?"}


@pytest.fixture
def ask(monkeypatch, tmp_path, jakim):
    """Asks version 2 the named cases; `asked` keeps every question the model was shown, turn by turn."""
    asked, environments, full = [], [], offscript.spec()
    monkeypatch.setattr(observability, "init", lambda environment, version: environments.append((environment, version)))

    def model(messages, info):
        asked.append([part.content for m in messages for part in m.parts if part.part_kind == "user-prompt"])
        return ModelResponse(parts=[TextPart(REPLIES.get(asked[-1][-1], "I cannot help with that."))])

    def go(*names, cap=None):
        monkeypatch.setattr(offscript, "spec", lambda: full | {"cases": [c for c in full["cases"] if c["id"] in names]})
        budget = Budget("eval", tmp_path / "neurons.sqlite")
        budget.cap = budget.cap if cap is None else cap
        direct = offscript_direct.Direct("v2", budget, jakim, FunctionModel(model, model_name="scripted"))
        file, finished = offscript.ask_all(direct, jakim, tmp_path)
        return file, finished, offscript.read_rows(file)

    go.asked, go.environments = asked, environments
    return go


def test_version_2_is_asked_in_the_eval_environment_and_judged_like_the_demo(ask):
    file, finished, rows = ask("london-en", "no-place-en", "capital-en")
    assert finished and file.name.startswith("offscript-v2-") and ask.environments == [("eval", "v2")]
    assert {row["case"]: row["failure"] for row in rows} == {"capital-en/1": "ok", "london-en/1": "no_tool", "no-place-en/1": "ok"}
    assert {row["release"] for row in rows} == {"masuk-waktu@2.0.0"} and all(row["neurons"] > 0 for row in rows)


def test_the_section_says_who_was_not_asked_through_the_site_and_counts_needless_times(ask, tmp_path):
    file, _, rows = ask("london-en", "no-place-en")
    text = offscript.render({file.stem: rows, "offscript-v3-20261224": rows[1:]}, tmp_path / "none")
    assert f"Not through the site: `{file.stem}`." in text
    assert f"a question back or a refusal: `{file.stem}`, 1 of 2; `offscript-v3-20261224`, 0 of 1." in text
    assert "Not through the site" not in offscript.render({"offscript-v3-20261224": rows}, tmp_path / "none")


def test_a_used_up_allowance_leaves_no_row(ask):
    _, finished, rows = ask("capital-en", cap=0.0)
    assert not finished and rows == []


def test_a_follow_up_sees_the_turn_before_it(ask, monkeypatch):
    monkeypatch.setattr(offscript, "right_time", lambda *_: offscript.Truth(offscript.datetime.now().date(), "20:00", frozenset()))
    _, _, rows = ask("switch-ipoh")
    assert [len(seen) for seen in ask.asked] == [1, 2] and len(rows) == 2


def test_only_the_versions_in_the_settings_can_be_asked(capsys):
    assert json.loads((ROOT / "eval" / "offscript.json").read_text(encoding="utf-8"))["asked_directly"] == ["v2"]
    with pytest.raises(SystemExit):
        offscript_direct.main(["--ask", "v3.2"])
