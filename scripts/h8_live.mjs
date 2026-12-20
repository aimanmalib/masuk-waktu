// H8 (PRD 3): golden-set questions asked through the DEPLOYED site in a real browser, one fresh page per question,
// on the phone view (WebKit, iPhone 13) or the laptop view (Chromium, 1440 wide). Writes one JSON line per question:
// what /api/ask answered, how long the visitor waited for it, whether the answer card showed, and console errors.
// eval/live.py then judges every line against JAKIM. The site's rate limit (agent/config/limits.json) applies to
// this script too, so ask at most that many questions per window:
//   node scripts/h8_live.mjs <base-url> <engine> <first> <count> <out.jsonl>
import { chromium, devices, webkit } from "@playwright/test";
import { appendFileSync, readFileSync } from "node:fs";
import { join } from "node:path";

const [base, engine, first, count, out] = process.argv.slice(2);
if (!out) throw new Error("usage: node scripts/h8_live.mjs <base-url> <engine> <first> <count> <out.jsonl>");
const root = new URL("..", import.meta.url).pathname;
const spec = JSON.parse(readFileSync(join(root, "eval", "live.json"), "utf8"));
const golden = JSON.parse(readFileSync(join(root, "eval", "golden.json"), "utf8")).cases;
const views = {
  "webkit-iphone13": { type: webkit, options: { ...devices["iPhone 13"] } },
  "chromium-1440": { type: chromium, options: { ...devices["Desktop Chrome"], viewport: { width: 1440, height: 900 } } },
};
if (!spec.engines.includes(engine) || !views[engine]) throw new Error(`engine must be one of ${spec.engines.join(", ")}`);
const ids = spec.cases.slice(Number(first), Number(first) + Number(count));

const browser = await views[engine].type.launch();
for (const id of ids) {
  const c = golden.find((g) => g.id === id);
  if (!c) throw new Error(`${id} is not in eval/golden.json`);
  const context = await browser.newContext(views[engine].options);
  const page = await context.newPage();
  const consoleErrors = [];
  page.on("console", (m) => { if (m.type() === "error") consoleErrors.push(m.text().slice(0, 300)); });
  page.on("pageerror", (e) => consoleErrors.push(String(e).slice(0, 300)));
  let sent = 0;
  page.on("request", (r) => { if (r.url().endsWith("/api/ask") && r.method() === "POST") sent = Date.now(); });
  const asked = page.waitForResponse((r) => r.url().endsWith("/api/ask") && r.request().method() === "POST", { timeout: 60_000 });
  const askedAt = new Date().toISOString();
  // /try?question= asks on load, the way a home example chip does
  await page.goto(`${base}/try?question=${encodeURIComponent(c.question)}`);
  const response = await asked;
  const reply = await response.json().catch(() => null); // resolves on the last byte
  const waited = Date.now() - sent;
  const card = await page.getByTestId("answer-card").waitFor({ timeout: 10_000 }).then(() => true, () => false);
  await page.waitForTimeout(500); // late console errors from rendering the card
  const row = {
    case: id, engine, asked_at: askedAt, http: response.status(),
    seconds: waited / 1000, card_shown: card, console_errors: consoleErrors,
    answer: reply?.answer ?? null, trace_id: reply?.trace_id ?? null, error: reply?.error ?? null,
    card_zone: reply?.card?.zone ?? null, neurons: reply?.happened?.neurons ?? null,
    tool_calls: (reply?.happened?.steps ?? []).filter((s) => s.kind === "tool")
      .map((s) => ({ name: s.name, arguments: s.arguments, status: s.status, error: s.error })),
  };
  appendFileSync(out, JSON.stringify(row) + "\n");
  console.log(`${engine} ${id} http=${row.http} ${row.seconds}s card=${card} zone=${row.card_zone} errors=${consoleErrors.length}`);
  await context.close();
}
await browser.close();
