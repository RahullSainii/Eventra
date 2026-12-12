import { defineConfig } from "@playwright/test";
import process from "node:process";
const browser = process.env.E2E_BROWSER;
if (!browser || !process.env.E2E_PASSWORD)
  throw new Error("Run python e2e.py at the repository root");
export default defineConfig({
  testDir: "e2e",
  workers: 1,
  retries: 0,
  timeout: 45000,
  globalTimeout: 300000,
  reporter: "list",
  use: {
    baseURL: "http://127.0.0.1:15173",
    browserName: browser === "firefox" ? "firefox" : "chromium",
    channel: browser === "chrome" ? "chrome" : undefined,
    actionTimeout: 8000,
    navigationTimeout: 15000,
  },
  webServer: [
    {
      command:
        "python -m uvicorn backend.main:app --host 127.0.0.1 --port 18000 --no-access-log",
      cwd: "..",
      url: "http://127.0.0.1:18000/openapi.json",
      timeout: 30000,
    },
    {
      command: "node node_modules/vite/bin/vite.js --mode e2e --port 15173",
      url: "http://127.0.0.1:15173",
      timeout: 30000,
    },
  ],
});
