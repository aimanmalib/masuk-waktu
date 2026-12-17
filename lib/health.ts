// The deploy check behind /api/healthz: the web container answers, AND it reaches the agent on the project network.
// 200 only when the agent's own /healthz says ok; anything else is 503 with a reason, never the agent's address.
export type Health = { ok: boolean; agent?: { release: string; model: string }; error?: "agent-unreachable" | "agent-unhealthy" };

export async function checkAgent(agentUrl: string, timeoutMs: number, get: typeof fetch = fetch): Promise<[Health, number]> {
  try {
    const response = await get(`${agentUrl.replace(/\/$/, "")}/healthz`, { signal: AbortSignal.timeout(timeoutMs), cache: "no-store" });
    const body = (await response.json().catch(() => null)) as { ok?: boolean; release?: string; model?: string } | null;
    if (!response.ok || body?.ok !== true) return [{ ok: false, error: "agent-unhealthy" }, 503];
    return [{ ok: true, agent: { release: String(body.release), model: String(body.model) } }, 200];
  } catch {
    return [{ ok: false, error: "agent-unreachable" }, 503];
  }
}
