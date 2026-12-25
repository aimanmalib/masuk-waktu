// What /api/feedback forwards to the agent: the answer's trace ID, a verdict and an optional short note.
// The agent checks again that the trace is one of its own answers; this only keeps malformed requests off it.

export type Verdict = "right" | "wrong";
export type FeedbackBody = { trace_id: string; verdict: Verdict; message?: string };
export type FeedbackReply = { ok?: boolean; feedback_id?: string; error?: "invalid" | "rate" | "unknown" | "off" | "unavailable"; retry_after?: number };

const TRACE = /^[0-9a-f]{32}$/;

export function parseFeedback(body: unknown, maxChars: number): FeedbackBody | null {
  if (!body || typeof body !== "object") return null;
  const { trace_id, verdict, message } = body as Record<string, unknown>;
  if (typeof trace_id !== "string" || !TRACE.test(trace_id)) return null;
  if (verdict !== "right" && verdict !== "wrong") return null;
  if (message !== undefined && typeof message !== "string") return null;
  const note = (message ?? "").trim();
  if (note.length > maxChars) return null;
  return { trace_id, verdict, ...(note ? { message: note } : {}) };
}

/** The status the route answers with for the agent's: its own 200 / 404 pass, anything else is "not reachable". */
export function feedbackStatus(status: number): number {
  return status === 200 || status === 404 ? status : 503;
}
