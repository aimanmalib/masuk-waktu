"""H5: span rows summed per trace, paging through the Sentry API, and differences over the tolerance flagged."""

import json
import sys
from pathlib import Path

import httpx
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from eval import sentry_pull  # noqa: E402
from eval.sentry_pull import BEGIN, END, compare, differs, pull, render, replaced, summarise  # noqa: E402


def span(trace, op, ms=0.0, tokens_in=None, tokens_out=None):
    return {"trace": trace, "span.op": op, "span.duration": ms, "gen_ai.usage.input_tokens": tokens_in,
            "gen_ai.usage.output_tokens": tokens_out}


def row(trace, tokens_in=900, tokens_out=50, latency=2000, correct=True, run="v1-70b-202612161010"):
    return {"run": run, "case": f"c-{trace}", "set": "golden", "version": "v1", "alias": "70b", "trace_id": trace,
            "correct": correct, "failure": "ok" if correct else "wrong_zone_valid", "input_tokens": tokens_in,
            "output_tokens": tokens_out, "latency_ms": latency}


def test_chat_tokens_are_summed_and_the_invoke_agent_span_gives_the_time():
    found = summarise([span("a", "gen_ai.invoke_agent", 1990.04), span("a", "gen_ai.chat", 500, 400, 20),
                       span("a", "gen_ai.chat", 600, 500, 30), span("b", "gen_ai.chat", 100, 10, None)])
    assert found["a"] == {"chat_spans": 2, "tokens_in": 900, "tokens_out": 50, "invoke_ms": 1990.0}
    assert found["b"]["invoke_ms"] is None and found["b"]["tokens_out"] == 0


def test_a_difference_over_one_percent_is_flagged_and_one_under_is_not():
    assert not differs(1009, 1000) and differs(1011, 1000)
    traces = {"a": {"tokens_in": 900, "tokens_out": 50, "invoke_ms": 1995.0},
              "b": {"tokens_in": 950, "tokens_out": 50, "invoke_ms": None}}
    c = compare([row("a"), row("b"), row("gone")], traces)
    assert (c["answers"], c["found"], c["right"]) == (3, 2, 2)
    assert (c["token_flags"], c["time_flags"], c["untimed"]) == (1, 0, 1)


def test_pull_follows_next_pages_and_keeps_only_numbers(tmp_path, monkeypatch):
    monkeypatch.setenv("SENTRY_ORG", "org")
    pages = {None: ([span("a", "gen_ai.chat", 5, 900, 50)], '<https://x/next>; rel="next"; results="true"'),
             "https://x/next": ([span("a", "gen_ai.invoke_agent", 1990.0)], '<https://x/n2>; rel="next"; results="false"')}
    asked = []

    def answer(request):
        key = str(request.url) if str(request.url).startswith("https://x/") else None
        asked.append(request.url.params.get("query"))
        data, link = pages[key]
        return httpx.Response(200, json={"data": data}, headers={"link": link})

    client = httpx.Client(transport=httpx.MockTransport(answer))
    looked = pull(client, {"v1-70b-202612161010.jsonl": [row("a")]}, tmp_path)
    assert looked == {"v1-70b-202612161010": 1} and len(asked) == 2 and asked[0].endswith("trace:a")
    stored = json.loads((tmp_path / "v1-70b-202612161010.json").read_text())
    assert stored["traces"]["a"] == {"chat_spans": 1, "tokens_in": 900, "tokens_out": 50, "invoke_ms": 1990.0}
    assert pull(client, {"v1-70b-202612161010.jsonl": [row("a")]}, tmp_path) == {"v1-70b-202612161010": 0}


def test_a_partly_scanned_answer_is_refused_and_each_trace_is_asked_alone(tmp_path, monkeypatch):
    monkeypatch.setenv("SENTRY_ORG", "org")
    scanned, asked = {"dataScanned": "full"}, []

    def answer(request):
        asked.append(request.url.params["query"].rsplit("trace:", 1)[1])
        return httpx.Response(200, json={"data": [span(asked[-1], "gen_ai.chat", 5, 900, 50)], "meta": scanned})

    client, runs = httpx.Client(transport=httpx.MockTransport(answer)), {"v1-70b-202612161010.jsonl": [row("a"), row("b")]}
    pull(client, runs, tmp_path / "full")
    assert asked == ["a", "b"]
    scanned["dataScanned"] = "partial"
    with pytest.raises(ValueError, match="only part"):
        pull(client, runs, tmp_path / "partial")
    assert not (tmp_path / "partial" / "v1-70b-202612161010.json").exists()


def test_the_section_marks_flagged_and_unpulled_runs(tmp_path):
    (tmp_path / "v1-70b-202612161010.json").write_text(json.dumps({"traces": {
        "a": {"chat_spans": 2, "tokens_in": 900, "tokens_out": 50, "invoke_ms": 1995.0},
        "b": {"chat_spans": 2, "tokens_in": 900, "tokens_out": 50, "invoke_ms": 1500.0}}}))
    runs = {"v1-70b-202612161010.jsonl": [row("a"), row("b")],
            "v1-8b-202612170012.jsonl": [{**row("c", run="v1-8b-202612170012"), "alias": "8b"}]}
    text = render(runs, tmp_path)
    flagged = next(line for line in text.splitlines() if line.startswith("| `v1-70b"))
    assert "2/2" in flagged and "0 / 1 ⚠" in flagged
    assert "not pulled yet" in next(line for line in text.splitlines() if line.startswith("| `v1-8b"))
    assert text.startswith(BEGIN) and text.endswith(END)
    assert replaced(f"top\n\n{text}\n", "NEW") == "top\n\nNEW\n"


def test_measurements_h5_section_matches_the_committed_files():
    assert sentry_pull.main(["--check"]) == 0
