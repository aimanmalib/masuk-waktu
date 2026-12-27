// README pictures from the running site: three stills and the frames of the home-page demo (turned into a GIF by
// scripts/frames_to_gif.py). Every picture is the real product, nothing drawn.
//   node scripts/readme_media.mjs <base-url> <out-dir>
// A site behind HTTP basic auth: set E2E_USER and E2E_PASS (the same variables the e2e suite reads).
import { chromium, webkit, devices } from "@playwright/test";
import { mkdirSync, readFileSync } from "node:fs";
import { join } from "node:path";

const [base = "http://127.0.0.1:3000", out = "readme-media"] = process.argv.slice(2);
const PLAY = JSON.parse(readFileSync(new URL("../messages/en.json", import.meta.url), "utf8")).stage.play;
mkdirSync(join(out, "frames"), { recursive: true });
const auth = process.env.E2E_USER ? { httpCredentials: { username: process.env.E2E_USER, password: process.env.E2E_PASS ?? "" } } : {};

const FRAME_MS = 100; // pause between frames
const SETTLE_MS = 9000; // one run of the home-page demo, as in scripts/shots.mjs

async function shoot(launch, context, path, file, { play = false, wait = SETTLE_MS } = {}) {
  const browser = await launch();
  const page = await (await browser.newContext({ ...context, ...auth })).newPage();
  await page.goto(base + path, { waitUntil: "networkidle" });
  if (play) await page.getByRole("button", { name: PLAY, exact: true }).click();
  await page.waitForTimeout(wait);
  // The controls go to the top of the picture, so a phone shows the recorded spans and not only the page's introduction.
  if (play) await page.getByRole("button", { name: PLAY, exact: true }).evaluate((el) => el.scrollIntoView({ block: "start", behavior: "instant" }));
  await page.screenshot({ path: join(out, file) });
  console.log(join(out, file));
  await browser.close();
}

await shoot(() => chromium.launch(), { viewport: { width: 1440, height: 900 } }, "/", "home-desktop.png");
await shoot(() => webkit.launch(), devices["iPhone 13"], "/stage", "stage-iphone.png", { play: true });

// The three versions on the whole golden set, as the home page shows them (numbers from data/stage.json).
{
  const browser = await chromium.launch();
  const page = await (await browser.newContext({ viewport: { width: 1280, height: 900 }, ...auth })).newPage();
  await page.goto(base + "/", { waitUntil: "networkidle" });
  await page.getByTestId("home-versions").screenshot({ path: join(out, "home-versions.png") });
  console.log(join(out, "home-versions.png"));
  await browser.close();
}

// Home-page demo frames, desktop: the recorded v1 answer, the JAKIM time beside it, then the three green spans.
const browser = await chromium.launch();
const page = await (await browser.newContext({ viewport: { width: 1280, height: 800 }, ...auth })).newPage();
await page.goto(base + "/", { waitUntil: "domcontentloaded" });
// File name = milliseconds since load, so the GIF keeps real timing however slow each screenshot is.
for (const t0 = Date.now(); Date.now() - t0 < SETTLE_MS; ) {
  await page.screenshot({ path: join(out, "frames", `${String(Date.now() - t0).padStart(6, "0")}.png`) });
  await page.waitForTimeout(FRAME_MS);
}
await browser.close();
console.log(join(out, "frames"));
