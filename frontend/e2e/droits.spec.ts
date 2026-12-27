
import { expect, test } from "./base";
import { sansDefilementHorizontal, seConnecter, TAILLES } from "./outils";

const TOUS = ["Suivi", "À évaluer", "Fiches", "Carte", "Quotas", "Équipe", "Messages", "Réglages"];

const ONGLETS: Record<string, string[]> = {
  principale: TOUS,
  chef: ["Suivi", "À évaluer", "Fiches", "Carte", "Quotas", "Équipe", "Messages", "Réglages"],
  agent: ["Suivi", "Fiches", "Carte", "Quotas", "Messages"],
};

for (const [compte, attendus] of Object.entries(ONGLETS)) {
  test(`les onglets de ${compte} suivent ses droits`, async ({ page }) => {
    await seConnecter(page, compte);

    const liens = page.getByRole("navigation", { name: "Pages de l'enquête" }).getByRole("link");
    await expect(liens).toHaveText(attendus);
  });
}

test("une adresse interdite tapée à la main est refusée, sans données", async ({ page }) => {
  await seConnecter(page, "agent");

  for (const chemin of ["a-evaluer", "equipe", "reglages", "reglages?partie=zones"]) {
    await page.goto(`/enquetes/1/${chemin}`);
    await expect(page.getByRole("heading", { name: "Accès refusé" })).toBeVisible();
    await expect(page.getByText("Bientôt disponible")).toHaveCount(0);
  }
  await page.goto("/enquetes/2/suivi");
  await expect(page.getByRole("heading", { name: "Enquête inaccessible" })).toBeVisible();
  await expect(page.getByText("Enquête Beta")).toHaveCount(0);
});

test("dans Réglages, chacun ne voit que ses parties", async ({ page }) => {
  await seConnecter(page, "chef");
  await page.goto("/enquetes/1/reglages");

  const parties = page.getByRole("navigation", { name: "Parties des réglages" }).getByRole("link");
  await expect(parties).toHaveText(["Zones"]);
  await page.goto("/enquetes/1/reglages?partie=controles");
  await expect(page.getByRole("heading", { name: "Accès refusé" })).toBeVisible();
});

test("le bouton Écrire demande le droit d'envoyer", async ({ page }) => {
  await seConnecter(page, "chef");
  await page.goto("/enquetes/1/messages");
  await expect(page.getByRole("button", { name: "Écrire un message" })).toBeVisible();

  await page.context().clearCookies();
  await seConnecter(page, "agent");
  await page.goto("/enquetes/1/messages");
  await expect(page.getByRole("button", { name: "Écrire un message" })).toHaveCount(0);
});

test("la dernière enquête choisie ne suit pas un autre compte", async ({ page }) => {
  await seConnecter(page, "principale");
  await page.getByRole("button", { name: /changer d'enquête/ }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Enquête Beta" }).click();
  await expect(page).toHaveURL(/\/enquetes\/2\/suivi$/);

  await page.getByRole("button", { name: "Se déconnecter" }).click();
  await expect(page).toHaveURL(/\/connexion/);
  await seConnecter(page, "principale");
  await expect(page).toHaveURL(/\/enquetes\/2\/suivi$/);

  await page.getByRole("button", { name: "Se déconnecter" }).click();
  await expect(page).toHaveURL(/\/connexion/);
  await seConnecter(page, "seconde");
  await expect(page).toHaveURL(/\/enquetes\/1\/suivi$/);
});

test("une seule enquête : pas de sélecteur", async ({ page }) => {
  await seConnecter(page, "chef");

  await expect(page.getByRole("button", { name: /changer d'enquête/ })).toHaveCount(0);
});

for (const { nom, viewport } of TAILLES) {
  test.describe(nom, () => {
    test.use({ viewport });

    test("la navigation tient dans l'écran", async ({ page }) => {
      await seConnecter(page, "principale");
      const menu = page.getByRole("button", { name: "Ouvrir le menu" });
      const visibles = page.getByRole("link", { name: "Fiches" });

      if (nom === "téléphone") {
        await expect(menu).toBeVisible();
        await expect(visibles).toHaveCount(0);
        await menu.click();
        await page.getByRole("dialog").getByRole("link", { name: "Fiches" }).click();
        // Fermé après un choix.
        await expect(page.getByRole("dialog")).toHaveCount(0);
        await menu.click();
        await page.keyboard.press("Escape");
        await expect(page.getByRole("dialog")).toHaveCount(0);
        await menu.click();
        await expect(page.getByRole("dialog")).toBeVisible();
        // La fenêtre n'écoute les appuis à côté qu'un instant après son ouverture.
        await expect(async () => {
          await page.mouse.click(viewport.width - 10, 300);
          await expect(page.getByRole("dialog")).toHaveCount(0, { timeout: 500 });
        }).toPass();
      } else {
        await expect(menu).toBeHidden();
        await visibles.click();
      }
      await expect(page.getByRole("heading", { name: "Fiches" })).toBeVisible();
      await sansDefilementHorizontal(page);
    });
  });
}
