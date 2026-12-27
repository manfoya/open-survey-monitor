import { type Page } from "@playwright/test";

import { expect, test } from "./base";
import {
  fichesDe,
  lundiDernier,
  sansDefilementHorizontal,
  seConnecter,
  TAILLES,
} from "./outils";

const numero = (id: number) => String(id).padStart(4, "0");

// Une image d'un point, à la place du fond de carte : aucun appel vers OpenStreetMap.
const TUILE = Buffer.from(
  "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==",
  "base64",
);

const fond = (page: Page, present = true) =>
  page.route(/tile\.openstreetmap\.org/, (route) =>
    present ? route.fulfill({ contentType: "image/png", body: TUILE }) : route.abort(),
  );

const laSemaine = `du=${lundiDernier()}&au=${lundiDernier(6)}`;

test("zones, points regroupés, fiches sans position et fiche au toucher", async ({
  page,
  request,
}) => {
  const { enqueteId, id } = await fichesDe(request, "t.directrice");
  await fond(page);
  await seConnecter(page, "t.directrice");
  await page.goto(`/enquetes/${enqueteId}/carte`);
  const carte = page.getByRole("region", { name: "Carte des fiches" });
  await expect(carte.getByRole("link", { name: "OpenStreetMap" })).toBeVisible();
  await expect(carte.getByText("Quartier Fictif")).toBeVisible();
  await expect(carte.getByRole("button", { name: /fiches regroupées/ }).first()).toBeVisible();

  await page.goto(`/enquetes/${enqueteId}/carte?${laSemaine}&etat=invalide`);
  const marque = carte.getByRole("button", { name: `Fiche ${numero(id("t-loin"))}, Invalide` });
  await expect(marque).toBeVisible();
  await expect(carte.getByRole("button", { name: /Fiche/ })).toHaveCount(2);
  // Au clavier, comme au toucher.
  await marque.press("Enter");
  const fiche = page.getByRole("region", { name: "Fiche choisie" });
  await expect(fiche.getByRole("heading", { name: numero(id("t-loin")) })).toBeVisible();
  await expect(page).toHaveURL(new RegExp(`etat=invalide.*fiche=${id("t-loin")}`));
  await fiche.getByRole("link", { name: "Fermer la fiche" }).click();
  await expect(fiche).toHaveCount(0);
  await marque.click();
  await expect(fiche).toBeVisible();

  await page.goto(`/enquetes/${enqueteId}/carte?${laSemaine}`);
  const sans = page.getByRole("region", { name: "Fiches sans position" });
  await sans.getByRole("link", { name: new RegExp(numero(id("t-sans-gps"))) }).click();
  await expect(fiche.getByText("Aucune position reçue.")).toBeVisible();
});

test("le lien d'une fiche mène à son point", async ({ page, request }) => {
  const { enqueteId, id } = await fichesDe(request, "t.directrice");
  await fond(page);
  await seConnecter(page, "t.chef");
  await page.goto(`/enquetes/${enqueteId}/fiches/${id("t-masse-07")}`);
  await page.getByRole("link", { name: "Voir sur la Carte" }).click();
  await expect(page.getByRole("region", { name: "Fiche choisie" })).toBeVisible();
  await expect(
    page.getByRole("button", { name: new RegExp(`^Fiche ${numero(id("t-masse-07"))}`) }),
  ).toBeVisible();
});

test.describe(() => {
  // Le fond est coupé exprès.
  test.use({ erreursAttendues: /tile\.openstreetmap\.org/ });

  test("fond de carte absent : le reste marche", async ({ page, request }) => {
    const { enqueteId, id } = await fichesDe(request, "t.directrice");
    await fond(page, false);
    await seConnecter(page, "t.directrice");
    await page.goto(`/enquetes/${enqueteId}/carte?${laSemaine}&etat=invalide`);
    await expect(page.getByRole("status").filter({ hasText: "fond de carte" })).toBeVisible();
    await expect(page.getByText("Quartier Fictif")).toBeVisible();
    await page.getByRole("button", { name: new RegExp(`^Fiche ${numero(id("t-loin"))}`) }).click();
    await expect(page.getByRole("region", { name: "Fiche choisie" })).toBeVisible();
  });
});

test("un agent : ses points, les zones héritées, rien d'autre", async ({ page, request }) => {
  const { enqueteId, id } = await fichesDe(request, "t.directrice");
  await fond(page);
  await seConnecter(page, "t.agent1");
  await page.goto(`/enquetes/${enqueteId}/carte`);
  await expect(page.getByText("Quartier Fictif")).toBeVisible();
  await expect(page.getByRole("button", { name: /t\.agent2/ })).toHaveCount(0);
  await expect(page.getByRole("button", { name: /fiches regroupées/ }).first()).toBeVisible();
  await page.goto(`/enquetes/${enqueteId}/carte?fiche=${id("t-ok2")}`);
  await expect(page.getByText("Cette fiche n'existe pas")).toBeVisible();
});

test("liste coupée, carte vide, filtres refusés", async ({ page, request }) => {
  const enorme = await (await fichesDe(request, "g.directrice")).enqueteId;
  await fond(page);
  await seConnecter(page, "g.directrice");
  await page.goto(`/enquetes/${enorme}/carte`);
  await expect(page.getByText(/ne montre que les 5\s000 premières fiches/)).toBeVisible();
  await page.goto(`/enquetes/${enorme}/carte?du=2000-01-01&au=2000-01-02`);
  await expect(page.getByText("Aucune fiche à placer sur la carte.")).toBeVisible();
  await page.goto(`/enquetes/${enorme}/carte?du=2000-01-02&au=2000-01-01`);
  await expect(page.getByRole("alert").filter({ hasText: "La fin précède" })).toBeVisible();
});

for (const { nom, viewport } of TAILLES) {
  test.describe(nom, () => {
    test.use({ viewport });

    test("la carte et la fiche tiennent dans l'écran", async ({ page, request }) => {
      const { enqueteId, id } = await fichesDe(request, "t.directrice");
      await fond(page);
      await seConnecter(page, "t.directrice");
      await page.goto(`/enquetes/${enqueteId}/carte?${laSemaine}&fiche=${id("t-loin")}`);
      await expect(page.getByRole("region", { name: "Fiche choisie" })).toBeVisible();
      await expect(page.getByRole("link", { name: "OpenStreetMap" })).toBeVisible();
      await sansDefilementHorizontal(page);
      // Toucher un autre point amène la fiche à l'écran.
      await page.goto(`/enquetes/${enqueteId}/carte?${laSemaine}&etat=invalide`);
      await page
        .getByRole("button", { name: new RegExp(`^Fiche ${numero(id("t-courte"))}`) })
        .press("Enter");
      await expect(
        page.getByRole("heading", { name: numero(id("t-courte")) }),
      ).toBeInViewport();
    });
  });
}
