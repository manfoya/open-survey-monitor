import { defineConfig } from "@playwright/test";

/**
 * Le portail de démonstration, dans un vrai navigateur. À part des autres tests : l'API
 * tourne avec DEMO=1 sur sa propre base (voir backend/tests/e2e_demo.py).
 */
const PYTHON = process.env.OSM_PYTHON || "python";
const INTERFACE = process.env.E2E_COMPILE
  ? "npm run build && npm run start -- --port 3002"
  : "npm run dev -- --hostname localhost --port 3002";

export default defineConfig({
  testDir: "./e2e-demo",
  workers: 1,
  expect: { timeout: 10_000 },
  use: { baseURL: "http://localhost:3002", locale: "fr-FR" },
  webServer: [
    {
      command: `${PYTHON} -m tests.e2e_demo`,
      cwd: "../backend",
      url: "http://127.0.0.1:8002/",
      reuseExistingServer: false,
      timeout: 120_000,
    },
    {
      command: INTERFACE,
      url: "http://localhost:3002/connexion",
      env: { API_URL: "http://127.0.0.1:8002/api/v1" },
      reuseExistingServer: false,
      timeout: 300_000,
    },
  ],
});
