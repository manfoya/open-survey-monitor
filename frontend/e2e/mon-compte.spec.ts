import { expect, test } from "./base";
import { MOT_DE_PASSE, saisir, sansDefilementHorizontal, seConnecter, TAILLES } from "./outils";

const NOUVEAU = "Autre-mot-de-passe-3";

for (const compte of ["sans.enquete", "admin.fictif"]) {
  test(`${compte} change son mot de passe et reste connecté`, async ({ page }) => {
    await seConnecter(page, compte);
    await page.getByRole("link", { name: "Mon compte" }).click();
    await expect(page.getByRole("heading", { name: "Mon compte" })).toBeVisible();

    const changer = async (actuel: string, nouveau: string) => {
      await page.getByLabel("Mot de passe actuel").fill(actuel);
      await page.getByLabel(/^Nouveau mot de passe/).fill(nouveau);
      await page.getByLabel("Confirmez le nouveau mot de passe").fill(nouveau);
      await page.getByRole("button", { name: "Changer le mot de passe" }).click();
    };

    await changer("Faux-mot-de-passe", NOUVEAU);
    await expect(page.getByRole("alert").filter({ hasText: "incorrect" })).toBeVisible();

    await changer(MOT_DE_PASSE, NOUVEAU);
    await expect(page.getByText("Mot de passe changé.")).toBeVisible();
    await page.reload();
    await expect(page).toHaveURL(/\/mon-compte$/);

    // Les autres tests se servent du mot de passe de départ.
    await changer(NOUVEAU, MOT_DE_PASSE);
    await expect(page.getByText("Mot de passe changé.")).toBeVisible();
    await page.context().clearCookies();
    await page.goto("/connexion");
    await saisir(page, compte);
    await expect(page).not.toHaveURL(/\/connexion/);
  });
}

for (const taille of TAILLES) {
  test.describe(taille.nom, () => {
    test.use({ viewport: taille.viewport });

    test("on atteint Mon compte depuis une enquête", async ({ page }) => {
      await seConnecter(page, "chef");
      if (taille.viewport.width < 700) {
        await page.getByRole("button", { name: "Ouvrir le menu" }).click();
      }
      await page.getByRole("link", { name: "Mon compte" }).click();
      await expect(page.getByRole("heading", { name: "Mon compte" })).toBeVisible();
      await sansDefilementHorizontal(page);
    });
  });
}
