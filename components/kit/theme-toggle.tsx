"use client";

import { Moon, Sun } from "lucide-react";
import { THEME_COOKIE, type Theme } from "@/lib/theme";
import { useT } from "@/components/kit/providers";

const YEAR_SECONDS = 60 * 60 * 24 * 365;

/**
 * Light or dark. The page follows the device until the visitor presses this; choosing what the device already asks for
 * forgets the choice, so the page follows the device again. The icon and its name are picked by CSS (`dark:`), because the
 * server cannot know the device's setting. Hidden where the browser cannot switch (no light-dark(), see app/tokens.css).
 */
export function ThemeToggle() {
  const { t } = useT();
  const toggle = () => {
    const root = document.documentElement;
    const device: Theme = matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
    const next: Theme = (root.dataset.theme ?? device) === "dark" ? "light" : "dark";
    const follow = next === device;
    if (follow) delete root.dataset.theme;
    else root.dataset.theme = next;
    document.cookie = `${THEME_COOKIE}=${follow ? "" : next}; path=/; max-age=${follow ? 0 : YEAR_SECONDS}; samesite=lax`;
  };
  return (
    <button type="button" onClick={toggle} data-testid="theme" className="grid size-touch place-items-center rounded-lg hover:bg-secondary not-supports-[color:light-dark(red,red)]:hidden">
      <Moon aria-hidden="true" className="size-5 dark:hidden" />
      <Sun aria-hidden="true" className="hidden size-5 dark:block" />
      <span className="sr-only">
        <span className="dark:hidden">{t("nav.toDark")}</span>
        <span className="hidden dark:inline">{t("nav.toLight")}</span>
      </span>
    </button>
  );
}
