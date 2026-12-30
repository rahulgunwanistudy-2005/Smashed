import { defineConfig } from "@playwright/test";

const PORT = 8123;

export default defineConfig({
  testDir: "e2e",
  fullyParallel: true,
  workers: 4,
  timeout: 20_000,
  use: {
    baseURL: `http://localhost:${PORT}`,
    channel: process.env.CI ? undefined : "chrome",
    viewport: { width: 1440, height: 900 },
  },
  webServer: {
    command: `uv run uvicorn --factory smashed.app:create_app --port ${PORT}`,
    cwd: "..",
    url: `http://localhost:${PORT}/healthz`,
    env: {
      MODEL: "none",
      TWILIO_PHONE_NUMBER: "+14155550142",
      MAX_CALLS_PER_CALLER: "500",
      MAX_CALLS_PER_DAY: "1000",
      MAX_CALLS_AT_ONCE: "100",
      STARTS_PER_HOUR: "500",
    },
  },
});
