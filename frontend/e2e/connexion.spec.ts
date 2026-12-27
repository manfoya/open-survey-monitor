import { expect, test } from "@playwright/test";

import { API, MOT_DE_PASSE, saisir, seConnecter } from "./outils";

test("sans session, toute page mène à la connexion puis revient", async ({ page }) => {
  await page.goto("/enquetes/1/fiches");
  await expect(page).toHaveURL(/\/connexion\?retour=/);

  await saisir(page, "principale");

  await expect(page).toHaveURL(/\/enquetes\/1\/fiches$/);
});

test("un mauvais mot de passe est refusé sans détail", async ({ page }) => {
  await page.goto("/connexion");
  await saisir(page, "principale", "mauvais-mot-de-passe");

  await expect(page.getByRole("alert").filter({ hasText: "incorrect" })).toBeVisible();
  await expect(page.getByLabel("Identifiant")).toHaveValue("principale");
});

for (const ailleurs of [
  "https://exemple.invalid/",
  "//exemple.invalid/",
  "/\\exemple.invalid/",
  "javascript:alert(1)",
]) {
  test(`l'adresse de retour ${ailleurs} est ignorée`, async ({ page }) => {
    await page.goto(`/connexion?retour=${encodeURIComponent(ailleurs)}`);
    await saisir(page, "principale");

    await expect(page).toHaveURL(/^http:\/\/localhost:3001\/enquetes\/\d+\/suivi$/);
  });
}

test("le jeton reste hors de portée du navigateur", async ({ page, context }) => {
  await seConnecter(page, "principale");

  const [cookie] = (await context.cookies()).filter((c) => c.name === "osm_jeton");
  expect(cookie.httpOnly).toBe(true);
  expect(await page.evaluate(() => document.cookie)).not.toContain("osm_jeton");
  expect(await page.content()).not.toContain(cookie.value);
  expect(await page.evaluate(() => JSON.stringify([localStorage, sessionStorage]))).not.toContain(
    cookie.value,
  );
});

test("une personne sans enquête est prévenue", async ({ page }) => {
  await seConnecter(page, "sans.enquete");

  await expect(page).toHaveURL(/\/sans-enquete$/);
  await expect(page.getByText("n'est rattaché à aucune enquête")).toBeVisible();
  await page.getByRole("button", { name: "Se déconnecter" }).click();
  await expect(page).toHaveURL(/\/connexion$/);
});

test("une session refusée renvoie à la connexion avec un message", async ({ page, context }) => {
  await context.addCookies([
    { name: "osm_jeton", value: "jeton-perime", url: "http://localhost:3001" },
  ]);

  await page.goto("/enquetes/1/suivi");

  await expect(page).toHaveURL(/\/connexion\?motif=session$/);
  await expect(page.getByText("Votre session n'est plus valable")).toBeVisible();
  expect((await context.cookies()).map((c) => c.name)).not.toContain("osm_jeton");
});

test("un compte désactivé pendant sa session est renvoyé à la connexion", async ({
  page,
  request,
}) => {
  await seConnecter(page, "a.desactiver");
  await expect(page).toHaveURL(/\/suivi$/);
  // La page a fini de précharger : seul l'appui sur l'onglet interroge encore le serveur.
  await page.waitForLoadState("networkidle");
  const jeton = (
    await (
      await request.post(`${API}/auth/login`, {
        form: { username: "admin.fictif", password: MOT_DE_PASSE },
      })
    ).json()
  ).access_token;
  const entetes = { Authorization: `Bearer ${jeton}` };
  const comptes = await (await request.get(`${API}/admin/comptes`, { headers: entetes })).json();
  const cible = comptes.find((c: { username: string }) => c.username === "a.desactiver");
  await request.patch(`${API}/admin/comptes/${cible.id}`, {
    headers: entetes,
    data: { est_actif: false },
  });

  // Navigation dans l'application, sans rechargement.
  await page.getByRole("navigation").getByRole("link", { name: "Fiches" }).click();

  await expect(page.getByText("Votre session n'est plus valable")).toBeVisible();
});

test("un lien de déconnexion ne ferme pas une session valable", async ({ page }) => {
  await seConnecter(page, "principale");

  await page.goto("/deconnexion?motif=session");

  await expect(page).toHaveURL(/\/enquetes\/\d+\/suivi$/);
});
