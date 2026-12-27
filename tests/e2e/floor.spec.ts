import { expect, test } from "@playwright/test";
import { en, expectFloor, watch } from "./helpers";

// Visual floor, measured not eyeballed: no horizontal overflow (also at 320 px, also in the long language),
// every tappable thing at least 44 px, a clean console, on every page and in every state a judge can reach.
const PAGES = ["/", "/try", "/stage", "/dev"];
const NARROW = { width: 320, height: 640 };

for (const path of PAGES) {
  test(`floor ${path}`, async ({ page }) => {
    const log = watch(page);
    await page.goto(path);
    await expectFloor(page);
    await page.evaluate(() => window.scrollTo(0, document.documentElement.scrollHeight));
    await expectFloor(page);

    await page.setViewportSize(NARROW);
    await page.goto(path);
    await expectFloor(page);

    await page.getByRole("button", { name: "BM", exact: true }).click();
    await expect(page.locator("html")).toHaveAttribute("lang", "ms");
    await expectFloor(page);
    log.expectClean();
  });
}

for (const place of ["Johor Bahru", "Langkawi"]) test(`floor: the stage after a full replay at 320 px, ${place}`, async ({ page }) => {
  const log = watch(page);
  await page.setViewportSize(NARROW);
  await page.goto("/stage");
  await page.getByText(place, { exact: true }).click();
  await page.getByRole("button", { name: en.stage.play }).click();
  await expect(page.locator("[data-version=v1] [data-phase=done]")).toBeVisible();
  await expectFloor(page);
  await page.evaluate(() => window.scrollTo(0, document.documentElement.scrollHeight));
  await expectFloor(page);
  log.expectClean();
});
