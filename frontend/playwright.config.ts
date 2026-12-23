import { defineConfig, devices } from "@playwright/test";

// End-to-end tests drive the real stack: Next.js (BFF) + Django + Postgres
// + Redis. Locally they reuse servers you already run (runserver, npm run
// dev); in CI they start Django and the production build (the standalone
// server the Docker image runs: some bugs exist only there, F-006).
const CI = Boolean(process.env.CI);
const BASE_URL = process.env.E2E_BASE_URL ?? "http://localhost:3000";

export default defineConfig({
  testDir: "./e2e",
  timeout: 30_000,
  expect: { timeout: 10_000 },
  fullyParallel: true,
  forbidOnly: CI,
  retries: CI ? 1 : 0,
  workers: CI ? 2 : undefined,
  reporter: CI ? [["github"], ["html", { open: "never" }]] : "list",
  globalTeardown: "./e2e/teardown.ts",
  use: {
    baseURL: BASE_URL,
    trace: "retain-on-failure",
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
  webServer: [
    {
      command: "cd ../backend && uv run python manage.py runserver 127.0.0.1:8000 --noreload",
      url: "http://127.0.0.1:8000/healthz",
      reuseExistingServer: !CI,
      timeout: 60_000,
    },
    {
      command: CI ? "npm start" : "npm run dev",
      env: { PORT: "3000", HOSTNAME: "localhost" },
      url: `${BASE_URL}/login`,
      reuseExistingServer: !CI,
      timeout: 120_000,
    },
  ],
});
