// The visitor's own choice of theme. No cookie = follow the device (app/tokens.css does that in CSS).
export type Theme = "light" | "dark";
export const THEME_COOKIE = "theme";
export const isTheme = (v: string | undefined): v is Theme => v === "light" || v === "dark";
