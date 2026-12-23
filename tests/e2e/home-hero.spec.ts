import { expect, test, type Page } from "@playwright/test";
import { en, expectFloor, fill, ms, probe, tokens, watch } from "./helpers";

// The home page hero plays the recorded wrong answer against the horizon; the header switch changes the theme.
const minutes = (time: string) => Number(time.slice(0, 2)) * 60 + Number(time.slice(3, 5));
const early = minutes(probe.truth.time) - minutes(probe.answer.time);
const hero = (page: Page) => page.getByTestId("horizon");
const ended = (page: Page) => hero(page).locator("[data-outcome=wrong]");

const rgb = (hex: string) => `rgb(${[1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16)).join(", ")})`;
const LIGHT = rgb(tokens.color.light.background);
const DARK = rgb(tokens.color.dark.background);
const ground = (page: Page) => page.evaluate(() => getComputedStyle(document.body).backgroundColor);

test("hero: the agent answers first, JAKIM's time lands later, and it can be played again", async ({ page }) => {
  const log = watch(page);
  await page.goto("/");
  const agent = hero(page).getByText(en.probe.agentSaid).locator("..");
  const stamp = hero(page).locator("[data-stamp]");
  await expect(stamp).toHaveCount(0);
  await expect(agent).toHaveCSS("opacity", "1");
  await expect(agent).toContainText(probe.answer.time);
  await expect(ended(page)).toBeVisible();
  await expect(hero(page)).toContainText(probe.truth.time);
  await expect(stamp).toHaveText(fill(en.probe.early, { minutes: early }));
  await page.getByRole("button", { name: en.hero.replay }).click();
  await expect(stamp).toHaveCount(0);
  await expect(ended(page)).toBeVisible();
  log.expectClean();
});

for (const width of [320, 360, 390]) {
  test(`hero: nothing overflows or overlaps at ${width} px at rest, in both languages`, async ({ page }) => {
    await page.emulateMedia({ reducedMotion: "reduce" });
    await page.setViewportSize({ width, height: 664 });
    await page.goto("/");
    for (const [code, copy] of [["EN", en], ["BM", ms]] as const) {
      await page.getByRole("button", { name: code, exact: true }).click();
      await expect(page.getByRole("heading", { level: 1 })).toHaveText(copy.hero.title);
      await expect(ended(page)).toBeVisible();
      await expectFloor(page);
      const overlaps = await hero(page).evaluate((el) => {
        const boxes = [...el.querySelectorAll("p, [data-stamp]")]
          .filter((n) => getComputedStyle(n).visibility !== "hidden" && n.textContent)
          .map((n) => {
            const range = document.createRange();
            range.selectNodeContents(n);
            return { text: n.textContent, box: range.getBoundingClientRect() };
          });
        const hit = (a: DOMRect, b: DOMRect) => a.left < b.right - 1 && b.left < a.right - 1 && a.top < b.bottom - 1 && b.top < a.bottom - 1;
        return boxes.flatMap((a, i) => boxes.slice(i + 1).filter((b) => hit(a.box, b.box)).map((b) => `${a.text} | ${b.text}`));
      });
      expect(overlaps).toEqual([]);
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
