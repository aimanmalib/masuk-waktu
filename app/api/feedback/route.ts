import feedback from "@/agent/config/feedback.json";
import limits from "@/agent/config/limits.json";
import web from "@/data/try.json";
import ranges from "@/data/cloudflare-ips.json";
import { clientIp } from "@/lib/client-ip";
import { SlidingWindow } from "@/lib/rate-limit";
import { feedbackStatus, parseFeedback, type FeedbackReply } from "@/lib/feedback";

// "The time is right / wrong" under an answer. Like /api/ask, the browser never reaches the agent (nor Sentry's DSN):
// this route checks the body, applies the question's rate limit in a window of its own, and forwards it.
export const dynamic = "force-dynamic";

const limiter = new SlidingWindow(limits.rate_limit.requests, limits.rate_limit.window_minutes * 60_000);
const reply = (body: FeedbackReply, status: number, headers: Record<string, string> = {}) =>
  Response.json(body, { status, headers: { "Cache-Control": "no-store", ...headers } });

export async function POST(request: Request) {
  if (!feedback.enabled) return reply({ error: "off" }, 404);
  const body = parseFeedback(await request.json().catch(() => null), feedback.max_message_chars);
  if (!body) return reply({ error: "invalid" }, 400);

  const wait = limiter.hit(clientIp(request.headers, ranges));
  if (wait !== null) return reply({ error: "rate", retry_after: wait }, 429, { "Retry-After": String(wait) });

  const agent = (process.env.AGENT_URL || web.agentUrl).replace(/\/$/, "");
  try {
    const response = await fetch(`${agent}/feedback`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
      signal: AbortSignal.timeout(web.feedbackTimeoutSeconds * 1000),
      cache: "no-store",
    });
    const status = feedbackStatus(response.status);
    if (status === 503) return reply({ error: "unavailable" }, 503);
    return reply((await response.json()) as FeedbackReply, status);
  } catch {
    return reply({ error: "unavailable" }, 503);
  }
}
