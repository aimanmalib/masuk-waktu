import kit from "@/kit.config.json";
import raw from "@/data/demo.json";
import { callText, isPending, spanId, stage, type StageRun } from "@/lib/stage";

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
  /** "auto" = the device's setting, with a switch in the header; "light" / "dark" = that one, no switch. */
  theme: "auto" | "light" | "dark";
  accent: string;
  radius: number;
};

/** Public address. KIT_URL overrides kit.config.json for local checks and previews; production reads the file. */
export const siteUrl = (process.env.KIT_URL || config.url).replace(/\/$/, "");

/** One span of a recorded run. `ms` is the replay pace on screen, not a measured duration. */
export type Span = { id: string; op: string; ms: number };
export type ZoneTime = { zone: string; zoneName: string; time: string };

// The run the home page replays: the newest recorded v1 answer to the first stage case (data/stage.json).
const heroCase = stage.cases[0];
const heroRun = heroCase.runs.find((r) => !isPending(r)) as StageRun;
const probe = {
  measuredOn: heroRun.askedAt.slice(0, 10),
  place: heroCase.place,
  prayer: heroCase.prayer,
  answer: { zone: heroRun.zone ?? "", zoneName: heroRun.zoneName ?? "", time: heroRun.answerTime ?? "" },
  truth: { zone: heroCase.truth!.zone, zoneName: heroCase.truth!.zoneName, time: heroCase.truth!.time },
  spans: heroRun.steps.map((step, i) => ({
    id: spanId(heroRun.steps, i),
    op: step.kind === "tool" ? `execute_tool ${callText(step)}` : "chat",
    ms: step.paceMs,
  })),
};

// What the pages show (example questions, honest limits) lives in data/demo.json; the recorded run in data/stage.json.
export const demo = {
  ...(raw as {
    examples: { id: string; lang: string }[];
    limits: string[];
    hero: { startDelayMs: number; rewindMs: number; leadMinutes: number; settleMs: number };
  }),
  probe: probe as { measuredOn: string; place: string; prayer: string; answer: ZoneTime; truth: ZoneTime; spans: Span[] },
};

/** "18:58" → minutes since midnight, and back. */
export const toMinutes = (time: string): number => Number(time.slice(0, 2)) * 60 + Number(time.slice(3, 5));
export const toClock = (minutes: number): string => {
  const m = Math.floor(minutes);
  return `${String(Math.floor(m / 60)).padStart(2, "0")}:${String(m % 60).padStart(2, "0")}`;
};

/** Minutes between two "HH:MM" times on the same day (b − a). */
export function minutesBetween(a: string, b: string): number {
  return toMinutes(b) - toMinutes(a);
}

/** How many minutes early the recorded wrong answer was (positive = early). */
export const earlyBy = minutesBetween(demo.probe.answer.time, demo.probe.truth.time);
