import limits from "@/agent/config/limits.json";
import web from "@/data/try.json";
import recordings from "@/data/recorded.json";
import ranges from "@/data/cloudflare-ips.json";
import { clientIp } from "@/lib/client-ip";
import { SlidingWindow } from "@/lib/rate-limit";
import { config } from "@/lib/config";
import { pickRecorded } from "@/lib/recorded";
import { forwardStatus, parseQuestion, type Reply } from "@/lib/answer";

// The browser never talks to the Python agent: this route checks the question, applies the per-visitor limit and
// forwards it inside the Docker network. The agent itself is not reachable from outside.
export const dynamic = "force-dynamic";

const limiter = new SlidingWindow(limits.rate_limit.requests, limits.rate_limit.window_minutes * 60_000);
const reply = (body: Reply, status: number, headers: Record<string, string> = {}) =>
  Response.json(body, { status, headers: { "Cache-Control": "no-store", ...headers } });

export async function POST(request: Request) {
  const asked = parseQuestion(await request.json().catch(() => null), limits.max_question_chars);
  if (!asked) return reply({ error: "invalid" }, 400);

  const wait = limiter.hit(clientIp(request.headers, ranges));
  if (wait !== null) return reply({ error: "rate", retry_after: wait }, 429, { "Retry-After": String(wait) });

  const agent = (process.env.AGENT_URL || web.agentUrl).replace(/\/$/, "");
  try {
    const response = await fetch(`${agent}/ask`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(asked),
      signal: AbortSignal.timeout(web.timeoutSeconds * 1000),
      cache: "no-store",
    });
    if (response.status === 422) return reply({ error: "invalid" }, 400);
    const body = (await response.json()) as Reply;
    // Out of free allowance: still an error, sent with a recorded answer that says when it was given.
    if (body.error === "budget") body.recorded = pickRecorded(asked.question, asked.lang ?? config.defaultLocale, recordings);
    return reply(body, forwardStatus(response.status, web.agentFailureStatus));
  } catch {
    return reply({ error: "unavailable" }, 503);
  }
}
