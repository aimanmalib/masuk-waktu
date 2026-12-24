// The /try route's pure parts: who is asking, how often, what is forwarded, which time is the big clock.
// The .ts files load through Node's type stripping (Node 22.18 and later), so no test runner is added.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { clientIp, inRange, isCloudflare } from "../lib/client-ip.ts";
import { SlidingWindow } from "../lib/rate-limit.ts";
import { callText, focusPrayer, forwardStatus, parseQuestion } from "../lib/answer.ts";

const root = join(fileURLToPath(import.meta.url), "..", "..");
const json = (file) => JSON.parse(readFileSync(join(root, file), "utf8"));
const ranges = json("data/cloudflare-ips.json");
const limits = json("agent/config/limits.json");
const headers = (values) => new Headers(values);

test("ranges match v4 and v6 addresses by prefix", () => {
  assert.ok(inRange("104.16.1.1", "104.16.0.0/13"));
  assert.ok(!inRange("104.24.0.1", "104.16.0.0/13"));
  assert.ok(inRange("2606:4700:10::6816:1", "2606:4700::/32"));
  assert.ok(!inRange("2606:4701::1", "2606:4700::/32"));
  assert.ok(isCloudflare("::ffff:172.64.1.1", ranges));
  assert.ok(!isCloudflare("203.0.113.9", ranges));
  assert.ok(!isCloudflare("not-an-address", ranges));
});

test("cf-connecting-ip counts only when Cloudflare connected", () => {
  const visitor = "198.51.100.7";
  assert.equal(clientIp(headers({ "x-real-ip": "172.64.1.1", "cf-connecting-ip": visitor }), ranges), visitor);
  // someone calling the origin directly cannot pick their own bucket
  assert.equal(clientIp(headers({ "x-real-ip": "203.0.113.9", "cf-connecting-ip": visitor }), ranges), "203.0.113.9");
  // without X-Real-Ip the last forwarded hop is the peer, never the first (which the caller wrote)
  assert.equal(clientIp(headers({ "x-forwarded-for": "1.2.3.4, 203.0.113.9" }), ranges), "203.0.113.9");
  assert.equal(clientIp(headers({}), ranges), "unknown");
});

test("the limit allows the configured number per window, then says how long to wait", () => {
  const { requests, window_minutes } = limits.rate_limit;
  const window = new SlidingWindow(requests, window_minutes * 60_000);
  for (let i = 0; i < requests; i++) assert.equal(window.hit("a", 1_000 + i), null);
  assert.equal(window.hit("a", 2_000), Math.ceil((1_000 + window_minutes * 60_000 - 2_000) / 1000));
  assert.equal(window.hit("b", 2_000), null, "another visitor has their own window");
  assert.equal(window.hit("a", 1_000 + window_minutes * 60_000 + 1), null, "the oldest hit has expired");
});

test("only a question the agent would take is forwarded", () => {
  const max = limits.max_question_chars;
  assert.deepEqual(parseQuestion({ question: "  Maghrib JB?  ", lang: "ms", conversation_id: "abcd1234" }, max), {
    question: "Maghrib JB?", lang: "ms", conversation_id: "abcd1234",
  });
  assert.deepEqual(parseQuestion({ question: "Asar?", lang: "fr", conversation_id: "a b" }, max), { question: "Asar?" });
  for (const bad of [null, "text", {}, { question: "   " }, { question: "x".repeat(max + 1) }, { question: 5 }]) {
    assert.equal(parseQuestion(bad, max), null);
  }
});

test("the big clock is a time from JAKIM's row that the answer names", () => {
  const times = json("tests/fixtures/ask/answer.json").card.times;
  assert.equal(focusPrayer("Maghrib is at 19:01 today.", times), "maghrib");
  assert.equal(focusPrayer("Maghrib pukul 7.01 malam, iaitu 19.01.", times), "maghrib");
  assert.equal(focusPrayer("Maghrib is at 18:57.", times), null, "a time not in the row is never shown big");
  assert.equal(focusPrayer(null, times), null);
});

test("a tool step reads as the call Sentry shows", () => {
  const step = json("tests/fixtures/ask/answer.json").happened.steps.find((s) => s.kind === "tool");
  assert.equal(callText(step), 'find_zone(place="Johor Bahru")');
});

test("a failed run goes out as the configured status, so Cloudflare keeps the agent's JSON body", () => {
  const failure = json("data/try.json").agentFailureStatus;
  assert.equal(failure, 503);
  for (const status of [500, 502, 503, 504]) assert.equal(forwardStatus(status, failure), failure);
  for (const status of [200, 400, 429]) assert.equal(forwardStatus(status, failure), status);
});
