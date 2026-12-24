import { readFileSync } from "node:fs";
import { join } from "node:path";
import { expect, test, type Page } from "@playwright/test";
import { en, expectFloor, fill, ownVisitor, visitorIp, watch } from "./helpers";

// /try against the real /api/ask route and a stub agent serving tests/fixtures/ask (shapes held to the agent's
// replies by agent/tests/test_api_web.py). Every state a visitor can reach: answer, follow-up, asked back, failures.
const fixture = (name: string) => JSON.parse(readFileSync(join(__dirname, "..", "fixtures", "ask", `${name}.json`), "utf8"));
const answer = fixture("answer");
const limits = JSON.parse(readFileSync(join(__dirname, "..", "..", "agent", "config", "limits.json"), "utf8"));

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
