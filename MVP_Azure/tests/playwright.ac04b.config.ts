import { defineConfig, devices } from "@playwright/test";

const web = { baseURL: "http://127.0.0.1:4187", serviceWorkers: "block" as const };
const pwa = { baseURL: "http://127.0.0.1:4188" };
export default defineConfig({
  testDir: "./e2e", fullyParallel: true, workers: 2, timeout: 35000, reporter: "list",
  use: { trace: "off", screenshot: "off", video: "off" },
  outputDir: "../dist/playwright/ac04b-candidate",
  webServer: [
    {command: "node ac04b-isolated-server.mjs web 4187", port: 4187, reuseExistingServer: false},
    {command: "node ac04b-isolated-server.mjs pwa 4188", port: 4188, reuseExistingServer: false},
  ],
  projects: [
    {name:"Web Chrome", testMatch:/(mvp|ac03-access|ac04-catalog|ac04b-templates)\.spec\.ts$/, grepInvert:/PWA bloquea la vista/, use:{...devices["Desktop Chrome"], ...web}},
    {name:"Web WebKit", testMatch:/(mvp|ac03-access|ac04-catalog|ac04b-templates)\.spec\.ts$/, grepInvert:/PWA bloquea la vista/, use:{...devices["Desktop Safari"], ...web}},
    {name:"Web Pixel 7", testMatch:/(mvp|ac03-access|ac04-catalog|ac04b-templates)\.spec\.ts$/, grepInvert:/PWA bloquea la vista/, use:{...devices["Pixel 7"], ...web}},
    {name:"Web iPhone 14", testMatch:/(mvp|ac03-access|ac04-catalog|ac04b-templates)\.spec\.ts$/, grepInvert:/PWA bloquea la vista/, use:{...devices["iPhone 14"], ...web}},
    {name:"PWA Chromium", testMatch:/(mvp|ac03-access|ac04-catalog|ac04b-templates)\.spec\.ts$/, grep:/AC-03|AC-04|PWA bloquea la vista/, use:{...devices["Desktop Chrome"], ...pwa}},
    {name:"PWA Pixel 7", testMatch:/(mvp|ac03-access|ac04-catalog|ac04b-templates)\.spec\.ts$/, grep:/AC-03|AC-04|PWA bloquea la vista/, use:{...devices["Pixel 7"], ...pwa}},
  ],
});
