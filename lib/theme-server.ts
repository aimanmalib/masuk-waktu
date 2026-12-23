import { cookies } from "next/headers";
import { config } from "@/lib/config";
import { THEME_COOKIE, isTheme, type Theme } from "@/lib/theme";

/** The theme this visitor chose, or undefined to follow the device. A site locked to one theme ignores the cookie. */
export async function getTheme(): Promise<Theme | undefined> {
  if (config.theme !== "auto") return undefined;
  const value = (await cookies()).get(THEME_COOKIE)?.value;
  return isTheme(value) ? value : undefined;
}
