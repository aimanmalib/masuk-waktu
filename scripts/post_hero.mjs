// The write-up's opening image: the stage after Play, cropped to the question and the three answer cards, so
// version 1's wrong time sits next to version 3's right one and JAKIM's time under each. A capture of the product,
// not a drawing: start the app first (npm run build && npm run start, or npm run dev), then
//   node scripts/post_hero.mjs [base-url]   -> public/post/hero-stage.png
import { chromium } from "@playwright/test";
import { join } from "node:path";
import { readFileSync } from "node:fs";

const [base = "http://127.0.0.1:3000"] = process.argv.slice(2);
const root = new URL("..", import.meta.url).pathname;
const en = JSON.parse(readFileSync(join(root, "messages", "en.json"), "utf8"));
const PAD = 32; // px around the cropped region, in CSS pixels

const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 1440, height: 1400 }, deviceScaleFactor: 1, colorScheme: "light" });
await page.goto(`${base}/stage`, { waitUntil: "networkidle" });
await page.getByRole("radio", { name: en.stage.lang.en, exact: true }).check({ force: true }).catch(() => {});
await page.getByRole("button", { name: en.stage.play, exact: true }).click();
await page.waitForFunction(() => {
  const recorded = document.querySelectorAll('section[data-state="recorded"]').length;
  return recorded > 0 && document.querySelectorAll('[data-phase="done"]').length === recorded;
}, null, { timeout: 60_000 });
await page.waitForTimeout(800); // the stamp settles

const boxes = await page.evaluate(() =>
  [document.querySelector('[data-testid="stage-question"]'), ...document.querySelectorAll("section[data-version] [data-outcome]")]
    .map((el) => el.getBoundingClientRect())
    .map((r) => ({ x: r.x + scrollX, y: r.y + scrollY, right: r.right + scrollX, bottom: r.bottom + scrollY })),
);
const x = Math.max(0, Math.min(...boxes.map((b) => b.x)) - PAD);
const y = Math.max(0, Math.min(...boxes.map((b) => b.y)) - PAD);
const clip = { x, y, width: Math.max(...boxes.map((b) => b.right)) + PAD - x, height: Math.max(...boxes.map((b) => b.bottom)) + PAD - y };
const out = join(root, "public", "post", "hero-stage.png");
await page.screenshot({ path: out, clip, fullPage: true });
console.log(`${out} ${Math.round(clip.width)}x${Math.round(clip.height)}`);
await browser.close();
