import web from "@/data/try.json";
import { checkAgent } from "@/lib/health";

// Read by deploy/deploy.sh after every deploy (ALIVE_PATHS): a new release is live only when this is 200.
export const dynamic = "force-dynamic";

export async function GET() {
  const [body, status] = await checkAgent(process.env.AGENT_URL || web.agentUrl, web.healthTimeoutSeconds * 1000);
  return Response.json(body, { status, headers: { "Cache-Control": "no-store" } });
}
