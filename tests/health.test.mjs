// /api/healthz, the deploy check: 200 only when the agent answers ok; 503 with a reason otherwise.
import { test } from "node:test";
import assert from "node:assert/strict";
import { checkAgent } from "../lib/health.ts";

const answer = (status, body) => async () => new Response(typeof body === "string" ? body : JSON.stringify(body), { status });

test("agent ok: 200 with its release and model", async () => {
  let asked = "";
  const get = async (url) => ((asked = url), new Response(JSON.stringify({ ok: true, release: "masuk-waktu@3.0.0", model: "70b" })));
  const [body, status] = await checkAgent("http://agent:8000/", 1000, get);
  assert.equal(status, 200);
  assert.equal(asked, "http://agent:8000/healthz");
  assert.deepEqual(body, { ok: true, agent: { release: "masuk-waktu@3.0.0", model: "70b" } });
});

test("agent answers but not ok: 503 unhealthy", async () => {
  for (const get of [answer(500, { ok: true }), answer(200, { ok: false }), answer(200, "not json")]) {
    const [body, status] = await checkAgent("http://agent:8000", 1000, get);
    assert.equal(status, 503);
    assert.deepEqual(body, { ok: false, error: "agent-unhealthy" });
  }
});

test("agent unreachable: 503 without its address", async () => {
  const get = async () => { throw new TypeError("fetch failed: connect ECONNREFUSED masuk-waktu-agent:8000"); };
  const [body, status] = await checkAgent("http://masuk-waktu-agent:8000", 1000, get);
  assert.equal(status, 503);
  assert.deepEqual(body, { ok: false, error: "agent-unreachable" });
  assert.ok(!JSON.stringify(body).includes("8000"));
});
