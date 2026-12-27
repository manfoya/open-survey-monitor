import { expect, type APIRequestContext, type Page } from "@playwright/test";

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

/** Le lundi de la semaine dernière, comme backend/tests/e2e_terrain.py. */
export function lundiDernier(plus = 0): string {
  const jour = new Intl.DateTimeFormat("en-CA", { timeZone: "Africa/Porto-Novo" }).format(
    new Date(),
  );
  const date = new Date(`${jour}T12:00:00Z`);
  date.setUTCDate(date.getUTCDate() - ((date.getUTCDay() + 6) % 7) - 7 + plus);
  return date.toISOString().slice(0, 10);
}

export async function jetonDe(request: APIRequestContext, compte: string) {
  const reponse = await request.post(`${API}/auth/login`, {
    form: { username: compte, password: MOT_DE_PASSE },
  });
  return { Authorization: `Bearer ${(await reponse.json()).access_token}` };
}

/** Les enquêtes du compte, et les fiches de l'une d'elles par identifiant de la source. */
export async function fichesDe(request: APIRequestContext, compte: string) {
  const headers = await jetonDe(request, compte);
  const [enquete] = await (await request.get(`${API}/enquetes/`, { headers })).json();
  const base = `${API}/enquetes/${enquete.id}`;
  const page = await (await request.get(`${base}/soumissions?taille=200`, { headers })).json();
  const fiches = new Map<string, { id: number; membre_id: number | null }>(
    page.elements.map((f: { id_source: string; id: number }) => [f.id_source, f]),
  );
  return {
    enqueteId: enquete.id as number,
    headers,
    base,
    id: (idSource: string) => fiches.get(idSource)!.id,
    fiche: (idSource: string) => fiches.get(idSource)!,
  };
}
