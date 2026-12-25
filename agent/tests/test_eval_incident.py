"""eval/incident.py: the right time must agree in two JAKIM periods, a failed answer is never counted right, the model
provider's address (it holds an account id) is not kept, and kept files are not rewritten."""

import json
import re
import sys
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from eval import incident  # noqa: E402
from eval.score import put_section  # noqa: E402
from masuk_waktu.jakim import JakimAnswer, PrayerDay  # noqa: E402

KL = ZoneInfo("Asia/Kuala_Lumpur")
TURN = {"question": "And tomorrow?", "expected_zone": "JHR02", "prayer": "maghrib", "day_offset": 1, "id": "t"}


class FakeJakim:
    """Maghrib is 19:07 on 25 Dec and 19:08 on 26 Dec in the month; the one-day answer can be given another minute."""

    def __init__(self, duration_minute: int = 8):
        self.minutes = {"month": 8, "duration": duration_minute}

    def now(self) -> datetime:
        return datetime(2026, 12, 25, 7, 0, tzinfo=KL)

    def fetch(self, zone, period="today", strict=False, day=None) -> JakimAnswer:
        days = [PrayerDay(date(2026, 12, d), "", {"maghrib": datetime(2026, 12, d, 19, m, tzinfo=KL)})
                for d, m in ((25, 7), (26, self.minutes[period]))]
        return JakimAnswer(zone, period, "OK!", False, days, {}, False)


class FakeSite:
    def __init__(self, status: int, reply: dict):
        self.status, self.reply, self.asked = status, reply, []

    def live(self):
        return "v3.1", "70b", "masuk-waktu@3.1.1"

    def wait_turn(self) -> None:
        pass

    def ask(self, question, lang, conversation):
        self.asked.append(conversation)
        return self.status, self.reply, 1.0


@pytest.fixture
def one_talk(monkeypatch):
    spec = {**incident.spec(), "conversations": [{"lang": "en", "turns": [TURN, TURN]}]}
    monkeypatch.setattr(incident, "spec", lambda: spec)


def reply(**over):
    call = {"name": "get_prayer_times", "arguments": {"zone": "JHR02"}, "status": "OK!", "error": None}
    return {"answer": "19:08", "trace_id": "a" * 32, "conversation_id": "given-by-site",
            "happened": {"tool_calls": [call], "neurons": 80.0}, **over}


def test_a_right_answer_and_the_conversation_the_site_gave_is_kept(one_talk):
    site = FakeSite(200, reply())
    rows = incident.ask(site, FakeJakim())
    assert [(row["correct"], row["expected"]["time"]) for row in rows] == [(True, "19:08")] * 2
    assert site.asked[1] == "given-by-site"


def test_a_failed_run_is_an_error_even_with_the_right_time_in_it(one_talk):
    for status, body in ((503, reply(error="failed")), (502, reply())):
        assert {row["failure"] for row in incident.ask(FakeSite(status, body), FakeJakim())} == {"error"}


def test_periods_that_disagree_stop_the_check(one_talk):
    with pytest.raises(ValueError, match="disagree"):
        incident.ask(FakeSite(200, reply()), FakeJakim(duration_minute=9))


def test_an_answer_waits_until_sentry_has_all_its_tool_spans():
    row = {"tool_calls": [{}, {}], "spans": [{"op": "http.server"}, {"op": "gen_ai.execute_tool"}]}
    assert not incident.whole(row)
    row["spans"].append({"op": "gen_ai.execute_tool"})
    assert incident.whole(row)
    assert not incident.whole({**row, "spans": row["spans"][1:]})


def test_only_jakims_address_is_kept_whole():
    jakim = "GET https://www.e-solat.gov.my/index.php?period=week&zone=JHR02"
    assert incident.without_addresses(jakim) == jakim
    assert incident.without_addresses("POST https://api.example.com/accounts/abc123/chat") == "POST api.example.com"


def test_a_kept_file_is_not_rewritten(tmp_path, monkeypatch):
    monkeypatch.setattr(incident, "ROOT", tmp_path)
    monkeypatch.setattr(incident, "spec", lambda: {"results_dir": "kept"})
    file = incident.keep("before", {"first": 1})
    with pytest.raises(FileExistsError):
        incident.keep("before", {"second": 2})
    assert json.loads(file.read_text(encoding="utf-8")) == {"first": 1}


def test_the_kept_evidence_says_what_it_is_cited_for():
    folder = ROOT / incident.spec()["results_dir"]
    files = {file.stem: file.read_text(encoding="utf-8") for file in folder.glob("*.json")}
    for text in files.values():
        assert not re.search(r"https?://(?!www\.e-solat\.gov\.my/)", text)
    kept = json.loads(files.pop("before"))
    assert list(kept["traces"]) == incident.spec()["before"]["traces"]
    for spans in kept["traces"].values():
        tools = [span for span in spans if span["what"] == "execute_tool get_prayer_times"]
        assert [span["status"] for span in tools] == ["error"]
        assert all(span["status"] == "ok" for span in spans if span["op"] == "gen_ai.chat")
    assert files
    for text in files.values():
        rows = json.loads(text)
        assert all(row["correct"] and row["http"] == 200 and incident.whole(row) for row in rows)
        asked = [datetime.fromisoformat(row["asked_at"]).astimezone(KL).date().isoformat() for row in rows]
        assert sum(row["expected"]["date"] > day for row, day in zip(rows, asked, strict=True)) >= 3


def test_the_section_says_which_period_was_read_and_when_the_alert_fired():
    text = incident.section()
    failed = [line for line in text.splitlines() if "| masuk-waktu@3.1.0 |" in line]
    assert len(failed) == 4 and all("| week | error |" in line for line in failed)
    assert [line.split(" | ")[-2] for line in text.splitlines() if "| masuk-waktu@3.1.1 |" in line] == ["cache"] + ["month"] * 3
    assert "11 seconds after the first event" in text


def test_the_section_follows_the_kept_spans():
    folder = ROOT / incident.spec()["results_dir"]
    kept = {file.stem: json.loads(file.read_text(encoding="utf-8")) for file in folder.glob("*.json")}
    before = kept.pop("before")
    quoted = before["traces"][incident.spec()["before"]["quoted"]]
    chat = next(span for span in quoted if span["op"] == "gen_ai.chat")
    chat["status"], chat["ms"] = "error", 4321.0
    rows = next(iter(kept.values()))
    rows[0].update(correct=False, http=503)
    text = incident.render(before, kept)
    assert re.search(r"chat \S+ +error +4,321 ms", text)
    assert "| 0/1 |" in text and "| 503 | no |" in text


def test_only_the_section_is_replaced():
    fresh = "<!-- X:begin -->\nnew\n<!-- X:end -->"
    assert put_section("a\n<!-- X:begin -->\nold\n<!-- X:end -->\nb\n", fresh) == f"a\n{fresh}\nb\n"
    assert put_section("a\n", fresh) == f"a\n\n{fresh}\n"


def test_check_fails_on_a_stale_section(tmp_path, monkeypatch):
    page = tmp_path / "MEASUREMENTS.md"
    page.write_text("# M\n", encoding="utf-8")
    monkeypatch.setattr(incident, "path", lambda name: page)
    assert incident.main(["--check"]) == 1
    assert incident.main(["--write"]) == 0
    assert incident.main(["--check"]) == 0
    page.write_text(page.read_text(encoding="utf-8").replace("| week |", "| today |", 1), encoding="utf-8")
    assert incident.main(["--check"]) == 1
