/**
 * Browser tests (e2e/). They start their own backend on port 8001 against a separate database,
 * procurement_assistant_e2e, seeded fresh by backend/scripts/seed_e2e.py, with every AI key blanked so no quota is
 * spent, and their own Vite server on 5174 pointed at it. The development servers (8000 / 5173) are left alone.
 * They use the installed Microsoft Edge (channel "msedge"); set E2E_BROWSER_CHANNEL=chrome to use Chrome instead.
 */
import { defineConfig } from "@playwright/test"

const python = process.env.E2E_PYTHON ?? (process.platform === "win32" ? ".venv\\Scripts\\python.exe" : ".venv/bin/python")
const blank = ["GEMINI_API_KEY", "GROQ_API_KEY", "NVIDIA_API_KEY", "OPENROUTER_API_KEY", "GROK_API_KEY", "QWEN_API_KEY",
  "LLM_TASK_MODELS", "COUNCIL_MODELS", "COUNCIL_MONITOR_MODEL", "GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET"]
const backendEnv: Record<string, string> = {
  ...(process.env as Record<string, string>),
  MONGODB_DB_NAME: "procurement_assistant_e2e",
  ...Object.fromEntries(blank.map((name) => [name, ""])),
}

export default defineConfig({
  testDir: "e2e",
  workers: 1,
  fullyParallel: false,
  retries: 0,
  timeout: 60_000,
  reporter: [["list"]],
  use: {
    baseURL: "http://localhost:5174",
    channel: process.env.E2E_BROWSER_CHANNEL ?? "msedge",
    headless: true,
    trace: "retain-on-failure",
  },
  webServer: [
    {
      command: `"${python}" -m scripts.seed_e2e && "${python}" -m uvicorn app.main:app --port 8001`,
      cwd: "../backend",
      url: "http://127.0.0.1:8001/health",
      env: backendEnv,
      reuseExistingServer: false,
      timeout: 120_000,
    },
    {
      command: "npx vite --port 5174 --strictPort",
      url: "http://localhost:5174",
      env: { ...(process.env as Record<string, string>), API_PROXY_TARGET: "http://127.0.0.1:8001" },
      reuseExistingServer: false,
      timeout: 60_000,
    },
  ],
})
