"""H1's check on spans read back from Sentry, without the network."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
from sentry_spans import check  # noqa: E402

CHAT = {"span.op": "gen_ai.chat", "gen_ai.usage.input_tokens": 300, "gen_ai.usage.output_tokens": 20,
        "gen_ai.request.model": "m"}
FULL = [{"span.op": "gen_ai.invoke_agent"}, CHAT, {"span.op": "gen_ai.execute_tool"}, CHAT]


def test_a_full_trace_passes():
    assert check(FULL, model_calls=2) == []


def test_missing_agent_spans_duplicate_chats_and_missing_tokens_are_named():
    assert check([CHAT, CHAT], 2) == ["no gen_ai.invoke_agent span", "no gen_ai.execute_tool span"]
    assert check(FULL + [CHAT], 2) == ["3 chat spans for 2 model calls"]
    no_tokens = dict(CHAT, **{"gen_ai.usage.output_tokens": None})
    assert check(FULL[:3] + [no_tokens], 2) == ["chat span without gen_ai.usage.output_tokens"]
