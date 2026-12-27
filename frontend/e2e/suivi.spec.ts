import { expect, test } from "@playwright/test";

import { fichesDe, lundiDernier, sansDefilementHorizontal, seConnecter, TAILLES } from "./outils";

test("le tableau, la semaine précédente et les fiches d'une case", async ({ page, request }) => {
  const { enqueteId, id } = await fichesDe(request, "t.directrice");
  await seConnecter(page, "t.directrice");
  await expect(page.getByRole("heading", { name: "Suivi" })).toBeVisible();
  // La semaine en cours : pas de semaine suivante, même demandée par l'adresse.
  await expect(page.getByRole("link", { name: "Semaine suivante" })).toHaveCount(0);
  await page.goto(`/enquetes/${enqueteId}/suivi?semaine=2099-01-05`);
  await expect(page.getByRole("link", { name: "Semaine suivante" })).toHaveCount(0);

  await page.getByRole("link", { name: "Semaine précédente" }).click();
  await expect(page.getByRole("link", { name: "Semaine suivante" })).toBeVisible();
  // Le dimanche a une fiche à évaluer : sa colonne est là.
  await expect(page.getByRole("columnheader", { name: "dim" })).toBeVisible();

  await page.getByRole("link", { name: /^t\.agent1, lundi.*4 fiches, 1 à évaluer$/ }).click();
  const jour = page.getByRole("region", { name: "Fiches du jour choisi" });
  await expect(jour.getByText("4 fiches reçues, dont 1 à évaluer.")).toBeVisible();
  await expect(jour.getByRole("link", { name: /Aucune position reçue/ })).toHaveAttribute(
    "href",
    `/enquetes/${enqueteId}/fiches/${id("t-sans-gps")}`,
  );
  await expect(jour.getByRole("link", { name: "Toutes les fiches de ce jour" })).toHaveAttribute(
    "href",
    new RegExp(`fiches\\?agent=\\d+&du=${lundiDernier()}&au=${lundiDernier()}`),
  );
  await expect(page.getByRole("row", { name: /Sans agent/ })).toBeVisible();
});

test("dernière synchro et fiches illisibles avec gerer_regles seulement", async ({ page }) => {
  await seConnecter(page, "t.superviseur");
  await page.getByText("voir lesquelles").click();
  await expect(page.getByText("fiche-abimee")).toBeVisible();

  await page.context().clearCookies();
  await seConnecter(page, "t.chef");
  await expect(page.getByRole("table")).toBeVisible();
  await expect(page.getByText("Dernière synchro")).toHaveCount(0);
  await expect(page.getByText("fiche-abimee")).toHaveCount(0);
  await expect(page.getByRole("row", { name: /Sans agent/ })).toHaveCount(0);
});

test("un agent ne voit que sa ligne, sans le détail des contrôles", async ({ page }) => {
  await seConnecter(page, "t.agent1");
  await page.getByRole("link", { name: "Semaine précédente" }).click();
  await expect(page.getByRole("link", { name: "Semaine suivante" })).toBeVisible();
  await expect(page.getByRole("rowheader", { name: "t.agent1" })).toBeVisible();
  await expect(page.getByRole("rowheader", { name: "t.agent2" })).toHaveCount(0);

  await page.getByRole("link", { name: /^t\.agent1, lundi/ }).click();
  const jour = page.getByRole("region", { name: "Fiches du jour choisi" });
  await expect(jour.getByRole("link", { name: /À évaluer/ })).toBeVisible();
  await expect(jour.getByText("Aucune position reçue")).toHaveCount(0);
});

test("liste vide et enquête terminée", async ({ page }) => {
  await seConnecter(page, "v.directrice");
  await expect(page.getByText("Aucun agent ni aucune fiche à afficher.")).toBeVisible();

  await page.context().clearCookies();
  await seConnecter(page, "c.directrice");
  await expect(page.getByText("Enquête terminée : lecture seule.")).toBeVisible();
  await expect(page.getByRole("table")).toBeVisible();
});

for (const { nom, viewport } of TAILLES) {
  test.describe(nom, () => {
    test.use({ viewport });

    test("le suivi tient dans l'écran et se parcourt au clavier", async ({ page }) => {
      await seConnecter(page, "t.directrice");
      await page.getByRole("link", { name: "Semaine précédente" }).press("Enter");
      await expect(page.getByRole("link", { name: "Semaine suivante" })).toBeVisible();
      await page.getByRole("link", { name: /^t\.agent1, lundi/ }).press("Enter");
      await expect(page.getByRole("heading", { name: /^t\.agent1, lundi/ })).toBeVisible();
      await sansDefilementHorizontal(page);
    });
  });
}
