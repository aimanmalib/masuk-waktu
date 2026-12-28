import { readFileSync } from "node:fs";
import { join } from "node:path";
import { expect, test, type Page } from "@playwright/test";
import { en, expectFloor, fill, ms, ownVisitor, visitorIp, watch } from "./helpers";

// /try against the real /api/ask route and a stub agent serving tests/fixtures/ask (shapes held to the agent's
// replies by agent/tests/test_api_web.py). Every state a visitor can reach: answer, follow-up, asked back, failures.
const fixture = (name: string) => JSON.parse(readFileSync(join(__dirname, "..", "fixtures", "ask", `${name}.json`), "utf8"));
const answer = fixture("answer");
const limits = JSON.parse(readFileSync(join(__dirname, "..", "..", "agent", "config", "limits.json"), "utf8"));
const feedbackSettings = JSON.parse(readFileSync(join(__dirname, "..", "..", "agent", "config", "feedback.json"), "utf8"));

test.beforeEach(({ page }) => ownVisitor(page));

async function ask(page: Page, question: string) {
  await page.getByLabel(en.try.label).fill(question);
  await page.getByRole("button", { name: en.try.ask, exact: true }).click();
}

test("an answer shows JAKIM's row, the trace ID and every step with its own numbers", async ({ page }) => {
  const log = watch(page);
  await page.goto("/try");
  await ask(page, "When is Maghrib in Johor Bahru today?");
  const card = page.getByTestId("answer-card");
  await expect(card).toBeVisible();
  await expect(page.getByTestId("answer")).toHaveText(answer.answer);
  // the big clock is the time the answer names, read from JAKIM's row
  await expect(card.getByTestId("clock")).toHaveText(answer.card.times.maghrib);
  await expect(card.locator("[data-focus]")).toHaveAttribute("data-prayer", "maghrib");
  await expect(card.getByTestId("zone")).toHaveText(fill(en.try.zone, { zone: answer.card.zone, zoneName: answer.card.zone_name }));
  await expect(card.getByRole("link", { name: en.try.source })).toHaveAttribute("href", /e-solat\.gov\.my/);
  await expect(page.getByTestId("trace-id")).toHaveText(answer.trace_id);

  const happened = page.getByTestId("happened");
  await expect(happened).toHaveAttribute("open", "");
  await expect(happened.locator("li[data-step]")).toHaveCount(answer.happened.steps.length);
  await expect(happened.locator("li[data-step=tool]").first()).toContainText('find_zone(place="Johor Bahru")');
  await expect(happened.locator("[data-failed]")).toHaveCount(0);
  await expect(page.getByTestId("total")).toContainText(`${answer.happened.latency_ms} ms`);
  await expect(page.getByRole("heading", { name: en.try.agent })).toBeFocused();
  await expectFloor(page);
  log.expectClean();
});

test("feedback on an answer is sent with that answer's trace ID, a verdict and the note", async ({ page }) => {
  const log = watch(page);
  const max = feedbackSettings.max_message_chars;
  await page.goto("/try");
  await ask(page, "When is Maghrib in Johor Bahru today?");
  const form = page.getByTestId("feedback");
  await expect(form.getByRole("group", { name: en.try.feedback.question })).toBeVisible();
  const wrong = form.getByRole("button", { name: en.try.feedback.wrong });
  await wrong.click();
  await expect(wrong).toHaveAttribute("aria-pressed", "true");
  await expect(form.getByRole("button", { name: en.try.feedback.right })).toHaveAttribute("aria-pressed", "false");
  const note = form.getByLabel(en.try.feedback.note);
  await expect(note).toHaveAttribute("maxlength", String(max));
  await note.fill("JAKIM's site says 19:05");
  await expect(form).toContainText(fill(en.try.feedback.count, { used: 23, max }));
  await expectFloor(page);

  const sent = page.waitForRequest((r) => r.url().endsWith("/api/feedback"));
  await form.getByRole("button", { name: en.try.feedback.send }).click();
  expect((await sent).postDataJSON()).toEqual({ trace_id: answer.trace_id, verdict: "wrong", message: "JAKIM's site says 19:05" });
  await expect(form).toHaveAttribute("data-state", "sent");
  await expect(page.getByRole("status").filter({ hasText: en.try.feedback.sent })).toBeVisible();
  log.expectClean();
});

test("feedback that fails says so and can be sent again", async ({ page }) => {
  await page.goto("/try");
  await ask(page, "When is Maghrib in Johor Bahru today?");
  const form = page.getByTestId("feedback");
  await page.route("**/api/feedback", (route) =>
    route.fulfill({ status: 503, contentType: "application/json", body: JSON.stringify({ error: "unavailable" }) }),
  );
  await form.getByRole("button", { name: en.try.feedback.right }).click();
  await form.getByRole("button", { name: en.try.feedback.send }).click();
  await expect(page.getByTestId("feedback-error")).toHaveText(en.try.feedback.errors.unavailable);
  await page.unroute("**/api/feedback");
  const again = page.waitForRequest((r) => r.url().endsWith("/api/feedback"));
  await form.getByRole("button", { name: en.try.feedback.send }).click();
  expect((await again).postDataJSON()).toEqual({ trace_id: answer.trace_id, verdict: "right" });
  await expect(form).toHaveAttribute("data-state", "sent");
  await page.setViewportSize({ width: 320, height: 640 });
  await expectFloor(page);
});

test("the feedback route refuses a malformed body or a trace that is not an answer of ours", async ({ request }) => {
  const bad = await request.post("/api/feedback", { data: { trace_id: "not-a-trace", verdict: "wrong" } });
  expect(bad.status()).toBe(400);
  const long = await request.post("/api/feedback", {
    data: { trace_id: answer.trace_id, verdict: "wrong", message: "x".repeat(feedbackSettings.max_message_chars + 1) },
  });
  expect(long.status()).toBe(400);
  const other = await request.post("/api/feedback", { data: { trace_id: "0123456789abcdef0123456789abcdef", verdict: "wrong" } });
  expect((await other.json()).error).toBe("unknown");
});

test("a follow-up is sent in the same conversation, and a new conversation forgets it", async ({ page }) => {
  await page.goto("/try");
  await ask(page, "When is Maghrib in Johor Bahru today?");
  await expect(page.getByTestId("answer-card")).toBeVisible();
  const followUp = page.waitForRequest((r) => r.url().endsWith("/api/ask"));
  await ask(page, "And tomorrow?");
  expect((await followUp).postDataJSON().conversation_id).toBe(answer.conversation_id);
  await expect(page.getByTestId("turn")).toHaveCount(2);
  // only the latest turn keeps its steps open
  await expect(page.getByTestId("happened").first()).not.toHaveAttribute("open", "");

  await page.getByRole("button", { name: en.try.newConversation }).click();
  await expect(page.getByTestId("turn")).toHaveCount(0);
  const fresh = page.waitForRequest((r) => r.url().endsWith("/api/ask"));
  await ask(page, "When is Maghrib in Johor Bahru today?");
  expect((await fresh).postDataJSON().conversation_id).toBeUndefined();
});

test("before the script loads the form still works: /try?question= is asked on load", async ({ page }) => {
  await page.goto(`/try?question=${encodeURIComponent("When is Maghrib in Johor Bahru today?")}`);
  await expect(page.getByTestId("answer-card")).toBeVisible();
  await expect(page).toHaveURL(/\/try$/);
  await expect(page.getByTestId("turn")).toHaveCount(1);
});

test("a question without a place is asked back, with no card", async ({ page }) => {
  const log = watch(page);
  await page.goto("/try");
  await ask(page, "When is Maghrib?");
  const turn = page.getByTestId("turn");
  await expect(turn).toHaveAttribute("data-state", "clarify");
  await expect(turn).toContainText(en.try.clarify);
  await expect(page.getByTestId("answer-card")).toHaveCount(0);
  log.expectClean();
});

test("failures say what happened and what to do next", async ({ page }) => {
  await page.goto("/try");
  // a run that failed shows how far it got, the failed step named, and the trace ID to find it in Sentry; the route
  // sends it as 503 with the agent's JSON (Cloudflare replaces the body of a 502)
  const failedResponse = page.waitForResponse((response) => response.url().endsWith("/api/ask"));
  await ask(page, "loop please");
  expect((await failedResponse).status()).toBe(503);
  await expect(page.getByTestId("error")).toHaveText(en.try.errors.failed);
  await expect(page.locator("[data-state=error]").getByTestId("trace-id")).toHaveText(fixture("failed").trace_id);
  await expect(page.getByTestId("happened").locator("[data-failed]")).toContainText("ModelRetry");

  await ask(page, "budget please");
  await expect(page.locator("[data-error=budget]")).toContainText(en.try.errors.budget);
  await expect(page.locator("[data-error=budget]").getByRole("link", { name: en.try.stage })).toBeVisible();

  await page.route("**/api/ask", (route) =>
    route.fulfill({ status: 429, contentType: "application/json", body: JSON.stringify({ error: "rate", retry_after: 290 }) }),
  );
  await ask(page, "Asar in Langkawi?");
  const { requests, window_minutes } = limits.rate_limit;
  await expect(page.locator("[data-error=rate]")).toHaveText(fill(en.try.errors.rate, { max: requests, minutes: window_minutes, wait: 5 }));

  await page.unroute("**/api/ask");
  await page.route("**/api/ask", (route) => route.abort());
  await ask(page, "Subuh in Kuching?");
  await expect(page.locator("[data-error=unavailable]")).toContainText(en.try.errors.unavailable);
  await page.setViewportSize({ width: 320, height: 640 });
  await expectFloor(page);
});

test("out of free allowance: a recorded answer, dated, with its own question and trace ID, in both languages", async ({ page }) => {
  const data = JSON.parse(readFileSync(join(__dirname, "..", "..", "data", "recorded.json"), "utf8"));
  const day = (iso: string, locale: string) =>
    new Intl.DateTimeFormat(locale, { day: "numeric", month: "long", year: "numeric", timeZone: "Asia/Kuala_Lumpur" }).format(new Date(iso));
  // the agent's refusal goes through the real route, which adds the recording and keeps the 503
  const refuse = async (messages: typeof en, lang: string, locale: string) => {
    const sent = page.waitForResponse((response) => response.url().endsWith("/api/ask"));
    await page.getByLabel(messages.try.label).fill("budget please");
    await page.getByRole("button", { name: messages.try.ask, exact: true }).click();
    const response = await sent;
    const body = await response.json();
    expect([response.status(), body.error, body.recorded.case]).toEqual([503, "budget", data.defaults[lang]]);
    expect(body.answer).toBeUndefined();
    const shown = page.getByTestId("recorded").last();
    const version = data.version.replace("v", "");
    await expect(shown.getByTestId("recorded-label")).toHaveText(fill(messages.try.recorded.label, { date: day(body.recorded.askedAt, locale), version }));
    await expect(shown.getByTestId("recorded-question")).toHaveText(`${messages.try.recorded.question} ${body.recorded.question}`);
    await expect(shown.getByTestId("recorded-answer")).toHaveText(body.recorded.answer);
    await expect(shown.getByTestId("recorded-time")).toHaveText(body.recorded.time);
    await expect(shown.locator("li[data-step=tool]")).toHaveCount(body.recorded.steps.length);
    await expect(shown.getByTestId("trace-id")).toHaveText(body.recorded.traceId);
    await expect(shown).toContainText(messages.try.recorded.trace);
    await expect(page.getByTestId("answer-card")).toHaveCount(0);
    await expectFloor(page);
    if (process.env.SHOTS_DIR) await page.screenshot({ path: join(process.env.SHOTS_DIR, `budget-${test.info().project.name}-${lang}-${page.viewportSize()!.width}.png`), fullPage: true });
  };
  await page.goto("/try");
  await refuse(en, "en", "en-MY");
  await page.setViewportSize({ width: 320, height: 640 });
  await page.goto("/try");
  await page.getByRole("button", { name: "BM", exact: true }).click();
  await expect(page.locator("html")).toHaveAttribute("lang", "ms");
  await refuse(ms, "ms", "ms-MY");
});

test("the route refuses a question the agent would refuse, without calling it", async ({ request }) => {
  const long = await request.post("/api/ask", { data: { question: "x".repeat(limits.max_question_chars + 1) } });
  expect(long.status()).toBe(400);
  expect(await long.json()).toEqual({ error: "invalid" });
});

test("one visitor gets the configured number of questions per window, another visitor is not affected", async ({ request }) => {
  const { requests } = limits.rate_limit;
  const post = (ip: string) => request.post("/api/ask", { data: { question: "Maghrib?" }, headers: { "x-real-ip": ip } });
  const visitor = visitorIp();
  for (let i = 0; i < requests; i++) expect((await post(visitor)).status()).toBe(200);
  const refused = await post(visitor);
  expect(refused.status()).toBe(429);
  expect(Number(refused.headers()["retry-after"])).toBeGreaterThan(0);
  expect((await refused.json()).error).toBe("rate");
  expect((await post(visitorIp())).status()).toBe(200);
});
