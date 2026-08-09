import { defineConfig, devices } from "@playwright/test";

export default defineConfig({
  testDir: "./e2e",
  fullyParallel: true,
  forbidOnly: Boolean(process.env.CI),
  retries: process.env.CI ? 2 : 0,
  reporter: "list",
  use: {
    baseURL: "http://127.0.0.1:3001",
    trace: "retain-on-failure",
  },
  projects: [
    { name: "desktop-chromium", use: { ...devices["Desktop Chrome"] } },
    { name: "mobile-chromium", use: { ...devices["Pixel 7"] } },
  ],
  webServer: {
    command: "npm run dev -- --hostname 127.0.0.1 --port 3001",
    url: "http://127.0.0.1:3001",
    env: {
      ...process.env,
      NEXT_PUBLIC_API_URL: "http://127.0.0.1:3001/api",
      NEXT_PUBLIC_ASSISTANT_ID: "banking_support",
      NEXT_PUBLIC_AUTH_SCHEME: "bearer",
    },
    reuseExistingServer: !process.env.CI,
    timeout: 120_000,
  },
});
