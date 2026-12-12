import { defineConfig, devices } from "@playwright/test";

export default defineConfig({
  testDir: "./e2e",
  fullyParallel: true,
  timeout: 35000,
  reporter: "list",
  use: { baseURL: "http://127.0.0.1:4173", trace: "off", screenshot: "off", video: "off" },
  projects: [
    { name: "Desktop Chrome", use: { ...devices["Desktop Chrome"] } },
    { name: "Desktop WebKit", use: { ...devices["Desktop Safari"] } },
    { name: "Pixel 7 emulado", use: { ...devices["Pixel 7"] } },
    { name: "iPhone 14 emulado", use: { ...devices["iPhone 14"] } },
  ],
});
