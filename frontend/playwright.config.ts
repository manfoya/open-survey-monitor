import { defineConfig } from "@playwright/test";

/**
 * Tests dans un vrai navigateur. Ils démarrent l'API sur une base de test jetable
 * (voir backend/tests/e2e_serveur.py) et l'interface.
 */
const PYTHON = process.env.OSM_PYTHON || "python";
/**
 * Par défaut « next dev » : seul React en développement écrit certaines erreurs, comme
 * deux éléments de même clé. E2E_COMPILE=1 essaie la version construite.
 */
const INTERFACE = process.env.E2E_COMPILE
  ? "npm run build && npm run start -- --port 3001"
  : "npm run dev -- --hostname localhost --port 3001";

export default defineConfig({
  testDir: "./e2e",
  // Une seule base, partagée : un test à la fois.
  workers: 1,
  // « next dev » compile chaque page à sa première visite.
  expect: { timeout: 10_000 },
  use: { baseURL: "http://localhost:3001", locale: "fr-FR" },
  webServer: [
    {
      command: `${PYTHON} -m tests.e2e_serveur`,
      cwd: "../backend",
      url: "http://127.0.0.1:8001/",
      reuseExistingServer: false,
      timeout: 120_000,
    },
    {
      command: INTERFACE,
      url: "http://localhost:3001/connexion",
      env: { API_URL: "http://127.0.0.1:8001/api/v1" },
      reuseExistingServer: false,
      timeout: 300_000,
    },
  ],
});
