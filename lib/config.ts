import kit from "@/kit.config.json";
import raw from "@/data/demo.json";

// Identity of this entry (name, URL, event, accent, radius) lives in kit.config.json.
export const config = kit as {
  name: string;
  slug: string;
  url: string;
  repo: string;
  slides: string;
  video: string;
  event: string;
  defaultLocale: string;
  locales: string[];
  theme: "light" | "dark";
  accent: string;
  radius: number;
};

/** Public address. KIT_URL overrides kit.config.json for local checks and previews; production reads the file. */
export const siteUrl = (process.env.KIT_URL || config.url).replace(/\/$/, "");

/** One span of a recorded run. `ms` is the replay pace on screen, not a measured duration. */
export type Span = { id: string; op: string; ms: number };
export type ZoneTime = { zone: string; zoneName: string; time: string };
export type StatusRow = { id: string; state: "works" | "scripted" | "notBuilt" };
export type VersionRow = { id: string; state: "recorded" | "pending" };

// What the pages show (the recorded probe, example questions, the build table) lives in data/demo.json.
export const demo = raw as {
  probe: { measuredOn: string; place: string; prayer: string; answer: ZoneTime; truth: ZoneTime; spans: Span[] };
  examples: { id: string; lang: string }[];
  versions: VersionRow[];
  build: StatusRow[];
};

/** Minutes between two "HH:MM" times on the same day (b − a). */
export function minutesBetween(a: string, b: string): number {
  const m = (t: string) => Number(t.slice(0, 2)) * 60 + Number(t.slice(3, 5));
  return m(b) - m(a);
}

/** How many minutes early the recorded wrong answer was (positive = early). */
export const earlyBy = minutesBetween(demo.probe.answer.time, demo.probe.truth.time);
