// Stills for the demo film, taken from the running site by a real browser: the home page after its recorded v1 demo,
// the stage after Play, and /try asked live (the deployed v3 agent) with one follow-up turn. Nothing is drawn.
//   node video/record.mjs <base-url> <out-dir>
// A site behind HTTP basic auth: set E2E_USER and E2E_PASS (the same variables the e2e suite reads).
// Writes <name>.png (1920 wide) and record.json (what was asked, the trace ids shown, when).
import { chromium } from "@playwright/test";
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";

const [base = "http://127.0.0.1:3000", out = "video/assets"] = process.argv.slice(2);
const en = JSON.parse(readFileSync(new URL("../messages/en.json", import.meta.url), "utf8"));
const { stills } = JSON.parse(readFileSync(new URL("./clips.json", import.meta.url), "utf8"));
const auth = process.env.E2E_USER ? { httpCredentials: { username: process.env.E2E_USER, password: process.env.E2E_PASS ?? "" } } : {};
mkdirSync(out, { recursive: true });

const browser = await chromium.launch({ args: ["--hide-scrollbars"] });
const context = await browser.newContext({ viewport: { width: 1280, height: 720 }, deviceScaleFactor: 1.5, colorScheme: "light", ...auth });
const page = await context.newPage();
const record = { base, at: new Date().toISOString(), stills: {} };

async function shot(name, fullPage = false) {
  await page.screenshot({ path: join(out, `${name}.png`), fullPage });
  console.log(join(out, `${name}.png`));
}

// Home: the recorded v1 answer beside JAKIM's time, once the page's own demo has played.
await page.goto(base + "/", { waitUntil: "networkidle" });
await page.waitForTimeout(stills.home.settle_ms);
await shot("home");

// Stage: the recorded runs, played to the end.
await page.goto(base + "/stage", { waitUntil: "networkidle" });
await page.getByRole("button", { name: en.stage.play, exact: true }).click();
await page.waitForTimeout(stills.stage.settle_ms);
await shot("stage", true);

// Try: the live agent, then a follow-up in the same conversation.
await page.goto(base + "/try", { waitUntil: "networkidle" });
const turns = page.getByTestId("turn");
for (const [i, question] of stills.try.questions.entries()) {
  await page.getByLabel(en.try.label).fill(question);
  await page.getByRole("button", { name: en.try.ask, exact: true }).click();
  await turns.nth(i).and(page.locator("[data-state]:not([data-state=pending])")).waitFor({ timeout: stills.try.answer_ms });
  await page.waitForTimeout(600);
  const turn = turns.nth(i);
  record.stills[`try-${i + 1}`] = {
    question,
    state: await turn.getAttribute("data-state"),
    answer: (await turn.getByTestId("answer").textContent().catch(() => null))?.trim() ?? null,
    zone: await turn.getByTestId("answer-card").getAttribute("data-zone").catch(() => null),
    traceId: (await turn.getByTestId("trace-id").textContent().catch(() => null))?.trim() ?? null,
  };
  await turn.getByTestId("happened").evaluate((d) => { d.open = true; }).catch(() => {});
  await shot(`try-${i + 1}`, true);
}

writeFileSync(join(out, "record.json"), JSON.stringify(record, null, 1) + "\n");
await browser.close();
