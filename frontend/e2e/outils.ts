import { expect, type Page } from "@playwright/test";

/** Comptes fictifs créés par backend/tests/e2e_serveur.py. */
export const MOT_DE_PASSE = "Mot-de-passe-fictif-1";
export const API = "http://127.0.0.1:8001/api/v1";

export const TAILLES = [
  { nom: "téléphone", viewport: { width: 390, height: 844 } },
  { nom: "tablette", viewport: { width: 834, height: 1112 } },
  { nom: "ordinateur", viewport: { width: 1360, height: 860 } },
];

export async function saisir(page: Page, identifiant: string, motDePasse = MOT_DE_PASSE) {
  await page.getByLabel("Identifiant").fill(identifiant);
  await page.getByLabel("Mot de passe", { exact: true }).fill(motDePasse);
  await page.getByRole("button", { name: "Se connecter" }).click();
}

export async function seConnecter(page: Page, identifiant: string) {
  await page.goto("/connexion");
  await saisir(page, identifiant);
  await expect(page).not.toHaveURL(/\/connexion/);
}

export async function sansDefilementHorizontal(page: Page) {
  const depasse = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  );
  expect(depasse).toBeLessThanOrEqual(0);
}
