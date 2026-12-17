import { defineConfig, devices } from "@playwright/test";

// The two views a judge uses: a phone (WebKit, iPhone 13) and a laptop (Chromium, 1440 wide).
// Tests run against the production build: `npm run build && npm run e2e`.
const PORT = Number(process.env.E2E_PORT ?? 4317);
const BASE = `http://127.0.0.1:${PORT}`;
// /try talks to a stub agent that serves the fixtures in tests/fixtures/ask (the agent's tests check their shape).
const AGENT_PORT = PORT + 1;
// E2E_BASE_URL = the deployed site instead (the real agent answers; the site login comes from E2E_USER / E2E_PASS):
//   E2E_BASE_URL=https://… npx playwright test judge-path floor
const LIVE = process.env.E2E_BASE_URL;
const login = process.env.E2E_USER ? { username: process.env.E2E_USER, password: process.env.E2E_PASS ?? "" } : undefined;

export default defineConfig({
  testDir: "tests/e2e",
  timeout: 90_000,
  // a real model answer takes longer than the stub's
  expect: { timeout: LIVE ? 45_000 : 20_000 },
  workers: 1,
  reporter: [["list"]],
  use: { baseURL: LIVE ?? BASE, httpCredentials: LIVE ? login : undefined, trace: "retain-on-failure" },
  projects: [
    { name: "webkit-iphone13", use: { ...devices["iPhone 13"] } },
    { name: "chromium-1440", use: { ...devices["Desktop Chrome"], viewport: { width: 1440, height: 900 } } },
  ],
  webServer: LIVE ? [] : [
    {
      command: `node tests/e2e/agent-stub.mjs ${AGENT_PORT}`,
      url: `http://127.0.0.1:${AGENT_PORT}/healthz`,
      reuseExistingServer: false,
      timeout: 30_000,
    },
    {
      command: `npm run start -- -p ${PORT} -H 127.0.0.1`,
      url: BASE,
      reuseExistingServer: false,
      timeout: 120_000,
      env: { AGENT_URL: `http://127.0.0.1:${AGENT_PORT}` },
    },
  ],
});
