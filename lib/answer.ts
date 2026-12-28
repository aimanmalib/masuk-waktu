// What /api/ask sends back (the agent's reply, or the web route's own refusal), and how the page reads it.
// Shapes match tests/fixtures/ask, which the agent's tests hold to the agent's real replies.

import type { Recorded } from "./recorded.ts";

export type ToolStep = {
  kind: "tool";
  name: string;
  arguments: Record<string, unknown>;
  status: string | null;
  payload_bytes: number | null;
  ms: number | null;
  error: string | null;
};
export type ModelStep = { kind: "model"; input_tokens: number; output_tokens: number; ms: number };
export type Happened = {
  steps: (ToolStep | ModelStep)[];
  model_calls: number;
  input_tokens: number;
  output_tokens: number;
  neurons: number;
  latency_ms: number;
};
export type Card = {
  zone: string;
  zone_name: string;
  state: string;
  date: string;
  hijri: string;
  times: Record<string, string>;
};
export type ErrorCode = "budget" | "failed" | "rate" | "unavailable" | "invalid";
export type Reply = {
  conversation_id?: string;
  trace_id?: string;
  answer?: string | null;
  /** The answer is the fixed sentence, not the model's words: it answered without looking anything up. */
  refused?: boolean;
  card?: Card | null;
  happened?: Happened;
  error?: ErrorCode;
  retry_after?: number;
  /** With `error: "budget"`: an earlier answer of the live version, never a reply to this question. */
  recorded?: Recorded;
};

/**
 * Which prayer the answer is about: the first HH:MM (or HH.MM) in the agent's words that is one of the card's times.
 * The card is JAKIM's row, so a time the model made up never becomes the big clock.
 */
export function focusPrayer(answer: string | null | undefined, times: Record<string, string>): string | null {
  for (const match of (answer ?? "").matchAll(/\b([01]?\d|2[0-3])[:.]([0-5]\d)\b/g)) {
    const time = `${match[1].padStart(2, "0")}:${match[2]}`;
    const key = Object.keys(times).find((name) => times[name] === time);
    if (key) return key;
  }
  return null;
}

/** "kind(arg="value")" the way the step list shows a tool call. */
export function callText(step: ToolStep): string {
  const args = Object.entries(step.arguments).map(([key, value]) => `${key}=${JSON.stringify(value)}`);
  return `${step.name}(${args.join(", ")})`;
}

const ID = /^[A-Za-z0-9_-]{8,64}$/;

/** The body the route forwards: a trimmed question within the agent's limit, and nothing it would refuse. */
export function parseQuestion(
  body: unknown,
  maxChars: number,
): { question: string; conversation_id?: string; lang?: "ms" | "en" } | null {
  if (!body || typeof body !== "object") return null;
  const { question, conversation_id, lang } = body as Record<string, unknown>;
  if (typeof question !== "string") return null;
  const text = question.trim();
  if (!text || text.length > maxChars) return null;
  return {
    question: text,
    ...(typeof conversation_id === "string" && ID.test(conversation_id) ? { conversation_id } : {}),
    ...(lang === "ms" || lang === "en" ? { lang } : {}),
  };
}

/**
 * The status /api/ask answers with when the agent replied `status`. A run that failed (5xx) goes out as `failure` (503 in
 * data/try.json): Cloudflare puts its own page in place of a 502 or 504 body, and the page needs the agent's JSON (what
 * happened, the trace ID) to say what went wrong.
 */
export function forwardStatus(status: number, failure: number): number {
  return status >= 500 ? failure : status;
}
