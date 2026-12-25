// A stand-in for the Python agent during the browser tests: it answers /ask with the fixtures in tests/fixtures/ask,
// which the agent's own tests hold to the shape of its real replies. The web route under test is the real one.
//   node tests/e2e/agent-stub.mjs <port>
import { createServer } from "node:http";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";

const dir = join(fileURLToPath(import.meta.url), "..", "..", "fixtures", "ask");
const fixture = (name) => JSON.parse(readFileSync(join(dir, `${name}.json`), "utf8"));
// /feedback: the answer fixture's trace takes it (tests/fixtures/feedback/sent.json); any other trace is not ours.
const sent = JSON.parse(readFileSync(join(dir, "..", "feedback", "sent.json"), "utf8"));
const STATUS = { answer: 200, clarify: 200, failed: 502, budget: 503 };

/** Which reply a question gets: a place in it is answered, "loop" fails, "budget" is refused, anything else is asked back. */
export function pick(question) {
  if (/loop/i.test(question)) return "failed";
  if (/budget/i.test(question)) return "budget";
  if (/johor|kuching|kuala lumpur|langkawi|esok|tomorrow/i.test(question)) return "answer";
  return "clarify";
}

const port = Number(process.argv[2] ?? 4318);
createServer((request, response) => {
  if (request.method === "GET" && request.url === "/healthz") {
    response.writeHead(200, { "Content-Type": "application/json" }).end('{"ok":true}');
    return;
  }
  let body = "";
  request.on("data", (chunk) => (body += chunk));
  request.on("end", () => {
    const parsed = JSON.parse(body || "{}");
    if (request.url === "/feedback") {
      const ours = parsed.trace_id === fixture("answer").trace_id;
      response.writeHead(ours ? 200 : 404, { "Content-Type": "application/json" }).end(JSON.stringify(ours ? sent : { error: "unknown" }));
      return;
    }
    const { question = "", conversation_id } = parsed;
    const name = pick(question);
    const reply = { ...fixture(name), ...(conversation_id ? { conversation_id } : {}) };
    response.writeHead(STATUS[name], { "Content-Type": "application/json" }).end(JSON.stringify(reply));
  });
}).listen(port, "127.0.0.1");
