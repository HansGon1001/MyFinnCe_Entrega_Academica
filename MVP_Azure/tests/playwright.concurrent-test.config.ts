import { fileURLToPath } from "node:url";
import { defineConfig } from "@playwright/test";

const enabled = process.env.MYFINNCE_E2E_CONCURRENCY_TEST === "1";
const root = new URL("../", import.meta.url);
if (enabled) {
  const required = ["DJANGO_SECRET_KEY", "MYFINNCE_TEST_APP_PASSWORD", "MYFINNCE_DEMO_A_PASSWORD", "MYFINNCE_DEMO_B_PASSWORD"];
  if (required.some((name) => !process.env[name])) throw new Error("Falta configuración del entorno ficticio TEST.");
  if (Object.keys(process.env).some((name) => /^(PG|MYFINNCE_MIGRATION_TARGET$)|(^|_)DATABASE_URL$/i.test(name))) {
    throw new Error("Retira los overrides de conexión antes de ejecutar la concurrencia en TEST.");
  }
}

export default defineConfig({
  testDir: "./e2e",
  testMatch: "test-financial-concurrency.spec.ts",
  workers: 1,
  retries: 0,
  timeout: 45000,
  reporter: "list",
  use: { baseURL: "http://localhost:4173", trace: "off", screenshot: "off", video: "off" },
  webServer: enabled ? [
    {
      command: "..\\.venv\\Scripts\\python.exe -B manage.py runserver 127.0.0.1:8000 --noreload",
      cwd: fileURLToPath(new URL("backend/", root)),
      port: 8000,
      reuseExistingServer: false,
      env: { DJANGO_SETTINGS_MODULE: "config.settings.test", DJANGO_ALLOWED_HOSTS: "localhost,127.0.0.1",
        MYFINNCE_ENABLE_POSTGRESQL: "1" },
    },
    {
      command: "npm.cmd run preview -- --port 4173 --strictPort",
      cwd: fileURLToPath(new URL("frontend/", root)),
      port: 4173,
      reuseExistingServer: false,
    },
  ] : undefined,
});
