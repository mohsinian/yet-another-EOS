import { defineConfig, devices } from "@playwright/test";

/**
 * One test, two browsers: the facilitator (the `page` fixture) drives, a second
 * browser (a manual context) follows. The stack under test is the compose project
 * l10-test; BASE_URL points at its edge service. Traces, screenshots and videos
 * are kept for failures only, in out/test-results/ (the HTML report lands in
 * out/playwright-report/). `out/` is the folder scripts/test.sh mounts from the host.
 */
export default defineConfig({
  testDir: "./tests",
  workers: 1,
  fullyParallel: false,
  retries: 0,
  timeout: 120_000,
  expect: { timeout: 10_000 },
  outputDir: "out/test-results",
  reporter: [["list"], ["html", { open: "never", outputFolder: "out/playwright-report" }]],
  use: {
    baseURL: process.env.BASE_URL ?? "http://localhost:8080",
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
    video: "retain-on-failure",
  },
  projects: [
    {
      name: "chromium",
      use: { ...devices["Desktop Chrome"], viewport: { width: 1440, height: 900 } },
    },
  ],
});
