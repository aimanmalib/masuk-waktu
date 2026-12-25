// /api/feedback's pure parts: what is forwarded to the agent, and which agent answers pass through.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { feedbackStatus, parseFeedback } from "../lib/feedback.ts";

const root = join(fileURLToPath(import.meta.url), "..", "..");
const json = (file) => JSON.parse(readFileSync(join(root, file), "utf8"));
const max = json("agent/config/feedback.json").max_message_chars;
const trace = "4f1c2b7a9e0d4c3b8a6f5e4d3c2b1a09";

test("only a 32-hex trace ID, a known verdict and a short note are forwarded", () => {
  assert.deepEqual(parseFeedback({ trace_id: trace, verdict: "wrong", message: "  early  ", email: "a@b.c", ip: "1.2.3.4" }, max), {
    trace_id: trace, verdict: "wrong", message: "early",
  });
  assert.deepEqual(parseFeedback({ trace_id: trace, verdict: "right", message: "   " }, max), { trace_id: trace, verdict: "right" });
  assert.ok(parseFeedback({ trace_id: trace, verdict: "wrong", message: "x".repeat(max) }, max));
  for (const bad of [
    null, "text", {},
    { trace_id: trace.toUpperCase(), verdict: "wrong" },
    { trace_id: trace.slice(1), verdict: "wrong" },
    { trace_id: `${trace}0`, verdict: "wrong" },
    { trace_id: trace, verdict: "late" },
    { trace_id: trace, verdict: "wrong", message: 5 },
    { trace_id: trace, verdict: "wrong", message: "x".repeat(max + 1) },
  ]) {
    assert.equal(parseFeedback(bad, max), null, JSON.stringify(bad));
  }
});

test("the agent's 200 and 404 pass through; anything else is 'not reachable'", () => {
  assert.deepEqual([200, 404, 422, 500, 503].map(feedbackStatus), [200, 404, 503, 503, 503]);
});

test("the stub's feedback reply has the shape the agent's tests hold it to", () => {
  assert.deepEqual(Object.keys(json("tests/fixtures/feedback/sent.json")).sort(), ["feedback_id", "ok"]);
});

test("both languages name every feedback text", () => {
  const keys = (node, prefix = "") => Object.entries(node).flatMap(([k, v]) => (typeof v === "object" ? keys(v, `${prefix}${k}.`) : [`${prefix}${k}`]));
  assert.deepEqual(keys(json("messages/ms.json").try.feedback).sort(), keys(json("messages/en.json").try.feedback).sort());
});
