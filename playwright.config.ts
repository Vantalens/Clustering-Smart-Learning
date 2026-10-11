import { defineConfig } from "@playwright/test";

const siteURL = process.env.E2E_SITE_URL ?? "http://localhost:3000";

export default defineConfig({
  testDir: "./tests/e2e",
  testIgnore: process.env.PERSISTENCE_MODE === "postgres" ? [] : ["**/persistent.spec.ts"],
  timeout: 30_000,
  retries: process.env.CI ? 1 : 0,
  workers: 1,
  reporter: [["list"], ["html", { open: "never" }]],
  use: {
    baseURL: siteURL,
    channel: process.env.E2E_BROWSER_CHANNEL ?? "msedge",
    screenshot: "only-on-failure",
    trace: "retain-on-failure",
    locale: "zh-CN",
  },
  webServer: [
    {
      command: "uv run uvicorn app.main:app --app-dir apps/api --port 8000",
      url: "http://127.0.0.1:8000/health/ready",
      timeout: 60_000,
      reuseExistingServer: !process.env.CI,
    },
    {
      command: "pnpm --filter @clustering/web dev",
      url: siteURL,
      timeout: 120_000,
      reuseExistingServer: !process.env.CI,
    },
  ],
});
