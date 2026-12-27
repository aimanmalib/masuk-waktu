import { expect, test, type Page } from "@playwright/test";
import { demo, en, expectFloor, fill, ms, probe, tokens, watch } from "./helpers";

// The home page hero plays the recorded wrong answer against the horizon; the header switch changes the theme.
const minutes = (time: string) => Number(time.slice(0, 2)) * 60 + Number(time.slice(3, 5));
const early = minutes(probe.truth.time) - minutes(probe.answer.time);
const hero = (page: Page) => page.getByTestId("horizon");
// Hyphenated words of the title whose letters sit on more than one line.
const brokenWords = (page: Page) =>
  page.getByRole("heading", { level: 1 }).evaluate((h1) => {
    const text = document.createTreeWalker(h1, NodeFilter.SHOW_TEXT);
    const broken: string[] = [];
    for (let node = text.nextNode(); node; node = text.nextNode()) {
      for (const word of (node.textContent ?? "").matchAll(/\S+-\S+/g)) {
        const range = document.createRange();
        range.setStart(node, word.index);
        range.setEnd(node, word.index + word[0].length);
        if (new Set([...range.getClientRects()].map((r) => Math.round(r.top))).size > 1) broken.push(word[0]);
      }
    }
    return broken;
  });
const ended = (page: Page) => hero(page).locator("[data-outcome=wrong]");

const rgb = (hex: string) => `rgb(${[1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16)).join(", ")})`;
const LIGHT = rgb(tokens.color.light.background);
const DARK = rgb(tokens.color.dark.background);
const ground = (page: Page) => page.evaluate(() => getComputedStyle(document.body).backgroundColor);

/** The whole finding: what the agent said, how early that is, and JAKIM's time. True only when a person can read all of it. */
const evidence = (page: Page, copy = en) =>
  hero(page).evaluate(
    (el, wanted) =>
      wanted.every((text) =>
        [...el.querySelectorAll("p, [data-stamp]")].some((n) => {
          if (n.textContent !== text) return false;
          for (let up: Element | null = n; up; up = up.parentElement) {
            const css = getComputedStyle(up);
            if (css.visibility === "hidden" || Number(css.opacity) < 1) return false;
          }
          return n.getBoundingClientRect().height > 0;
        }),
      ),
    [copy.probe.agentSaid, probe.answer.time, fill(copy.probe.early, { minutes: early }), probe.truth.time],
  );

/** Pairs of texts that touch, headline and the clock on the sun included; text cut away by a clipping parent does not count. */
const overlaps = (page: Page) =>
  page.evaluate(() => {
    const scene = document.querySelector("[data-testid=horizon]")!;
    const nodes = [document.querySelector("h1")!, ...scene.querySelectorAll("p, [data-stamp], span")];
    const boxes = nodes
      .filter((n) => getComputedStyle(n).visibility !== "hidden" && n.textContent && !(n.tagName === "SPAN" && n.closest("p")))
      .flatMap((n) => {
        const range = document.createRange();
        range.selectNodeContents(n);
        let clip = { top: -Infinity, bottom: Infinity };
        for (let up = n.parentElement; up; up = up.parentElement) {
          if (getComputedStyle(up).opacity === "0") return [];
          if (getComputedStyle(up).overflowY !== "hidden") continue;
          const r = up.getBoundingClientRect();
          clip = { top: Math.max(clip.top, r.top), bottom: Math.min(clip.bottom, r.bottom) };
        }
        // line by line: a wrapped headline leaves free space after its last word
        return [...range.getClientRects()]
          .map((r) => ({ of: n, text: n.textContent, left: r.left, right: r.right, top: Math.max(r.top, clip.top), bottom: Math.min(r.bottom, clip.bottom) }))
          .filter((r) => r.bottom - r.top > 1);
      });
    // the sun itself must stay clear of the headline, not only the clock on it
    const sun = scene.querySelector(".rounded-full:has(> span)")!.getBoundingClientRect();
    const line = scene.querySelector(".border-b-2")!.getBoundingClientRect().bottom;
    const title = boxes.filter((b) => b.of.tagName === "H1");
    const touched = title.some((r) => sun.top < line && r.left < sun.right && sun.left < r.right && sun.top < r.bottom - 1 && r.top < sun.bottom);
    const pairs = boxes.flatMap((a, i) =>
      boxes
        .slice(i + 1)
        .filter((b) => a.of !== b.of && a.left < b.right - 1 && b.left < a.right - 1 && a.top < b.bottom - 1 && b.top < a.bottom - 1)
        .map((b) => `${a.text} | ${b.text}`),
    );
    return touched ? [...pairs, "headline | sun"] : pairs;
  });

test("hero: the finding is in the page before any script runs", async ({ browser, baseURL }) => {
  const context = await browser.newContext({ javaScriptEnabled: false, baseURL });
  const page = await context.newPage();
  await page.goto("/");
  expect(await evidence(page)).toBe(true);
  await context.close();
});

test("hero: a replay the visitor asks for starts empty, the agent answers first and JAKIM's time lands later", async ({ page }) => {
  const log = watch(page);
  await page.goto("/");
  const stamp = hero(page).locator("[data-stamp]");
  const agent = hero(page).getByText(en.probe.agentSaid).locator("..");
  const replay = page.getByRole("button", { name: en.hero.replay });
  // the page's own run first: the button is away while it plays
  await expect(replay).toBeHidden();
  await expect(replay).toBeVisible();
  await replay.click();
  await expect(stamp).toHaveCount(0);
  await expect(agent).toHaveCSS("opacity", "0");
  await expect(agent).toHaveCSS("opacity", "1");
  await expect(stamp).toHaveCount(0);
  await expect(ended(page)).toBeVisible();
  await expect.poll(() => evidence(page)).toBe(true);
  log.expectClean();
});

for (const width of [320, 360, 390]) {
  test(`hero: while the page's own run plays at ${width} px the finding stays readable and nothing touches it, in both languages`, async ({ page }) => {
    await page.setViewportSize({ width, height: 664 });
    for (const [code, copy] of [["EN", en], ["BM", ms]] as const) {
      await page.goto("/");
      if (code === "BM") {
        await page.getByRole("button", { name: code, exact: true }).click();
        await expect(page.getByRole("heading", { level: 1 })).toHaveText(copy.hero.title);
        await page.goto("/");
      }
      const loaded = Date.now();
      const clocks = new Set<string>();
      const bad = new Set<string>();
      const playing = demo.hero.startDelayMs + probe.spans.reduce((sum: number, s: { paceMs: number }) => sum + s.paceMs, 0) + demo.hero.settleMs;
      while (Date.now() - loaded < playing + 500) {
        if (!(await evidence(page, copy))) bad.add("finding not readable");
        for (const pair of await overlaps(page)) bad.add(pair);
        clocks.add((await hero(page).locator(".rounded-full > span").first().textContent()) ?? "");
        await page.waitForTimeout(60);
      }
      expect([...bad]).toEqual([]);
      // it did play: the clock went back before the agent's time
      expect([...clocks].some((c) => minutes(c) < minutes(probe.answer.time))).toBe(true);
    }
  });

  test(`hero: nothing overflows or overlaps at ${width} px at rest, in both languages`, async ({ page }) => {
    await page.emulateMedia({ reducedMotion: "reduce" });
    await page.setViewportSize({ width, height: 664 });
    await page.goto("/");
    for (const [code, copy] of [["EN", en], ["BM", ms]] as const) {
      await page.getByRole("button", { name: code, exact: true }).click();
      await expect(page.getByRole("heading", { level: 1 })).toHaveText(copy.hero.title);
      await expect(ended(page)).toBeVisible();
      await expectFloor(page);
      expect(await brokenWords(page), "a hyphenated word of the title is split over two lines").toEqual([]);
      expect(await overlaps(page)).toEqual([]);
    }
  });
}

test("theme: follows the device, the switch wins over it from the first byte, and switching back forgets the choice", async ({ page }) => {
  const log = watch(page);
  await page.emulateMedia({ colorScheme: "light" });
  await page.goto("/");
  expect(await ground(page)).toBe(LIGHT);
  await page.emulateMedia({ colorScheme: "dark" });
  await expect.poll(() => ground(page)).toBe(DARK);
  await page.emulateMedia({ colorScheme: "light" });

  await page.getByRole("button", { name: en.nav.toDark }).click();
  await expect.poll(() => ground(page)).toBe(DARK);
  // the server sends the choice in the HTML, so there is no flash of the other theme
  const html = await (await page.context().request.get("/try")).text();
  expect(html).toMatch(/<html[^>]* data-theme="dark"/);
  await page.goto("/stage");
  expect(await ground(page)).toBe(DARK);

  await page.getByRole("button", { name: en.nav.toLight }).click();
  await expect.poll(() => ground(page)).toBe(LIGHT);
  expect((await page.context().cookies()).filter((c) => c.name === "theme")).toEqual([]);
  await page.emulateMedia({ colorScheme: "dark" });
  await expect.poll(() => ground(page)).toBe(DARK);
  // and the other way round: light chosen on a dark device
  await page.getByRole("button", { name: en.nav.toLight }).click();
  await page.reload();
  expect(await ground(page)).toBe(LIGHT);
  // a language change re-renders the document and must keep the choice
  await page.getByRole("button", { name: "BM", exact: true }).click();
  await expect(page.getByRole("button", { name: ms.nav.toDark })).toBeVisible();
  expect(await ground(page)).toBe(LIGHT);
  log.expectClean();
});
