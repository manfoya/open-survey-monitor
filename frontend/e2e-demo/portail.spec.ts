import { type Page } from "@playwright/test";

import { expect, test } from "../e2e/base";
import { sansDefilementHorizontal, TAILLES } from "../e2e/outils";

const REFUS = "Démonstration : rien n'est enregistré.";
const PAGES = ["suivi", "fiches", "quotas", "messages"];

async function entrer(page: Page, role: string) {
  await page.goto("/connexion");
  await page.getByRole("button", { name: new RegExp(`^${role}`) }).click();
  await expect(page).toHaveURL(/\/enquetes\/\d+\/suivi$/);
}

const refus = (page: Page) => page.getByRole("alert").filter({ hasText: REFUS });
const base = (page: Page) => page.url().replace(/(\/enquetes\/\d+)\/.*/, "$1");
const onglets = (page: Page) =>
  page.getByRole("navigation", { name: "Pages de l'enquête" }).getByRole("link");

async function bandeauPartout(page: Page) {
  const enquete = base(page);
  for (const chemin of PAGES) {
    await page.goto(`${enquete}/${chemin}`);
    await expect(page.getByText("Démonstration, données fictives")).toBeVisible();
    await expect(page.getByRole("button", { name: "Changer de rôle" })).toBeVisible();
  }
  await page.goto(`${enquete}/suivi`);
}

/** Refusé par un message sur la même page, jamais par une page d'erreur. */
async function exporter(page: Page) {
  await page.goto(`${base(page)}/fiches?etat=valide`);
  await page.getByRole("link", { name: "Exporter vers Excel" }).click();
  await expect(refus(page)).toBeVisible();
  await expect(page.getByRole("heading", { name: "Fiches", exact: true })).toBeVisible();
  await expect(page).toHaveURL(/etat=valide/);
}

async function ouvrirLaFicheDeCodjo(page: Page) {
  // La plus récente des fiches invalides de Codjo : 10 h 57, le dernier jour rempli.
  await page.goto(`${base(page)}/fiches?etat=invalide`);
  await page.getByRole("link").filter({ hasText: "codjo" }).first().click();
  await expect(page).toHaveURL(/\/fiches\/\d+/);
}

for (const { nom, viewport } of TAILLES) {
  test(`sur ${nom}, quatre rôles remplacent le formulaire`, async ({ page }) => {
    await page.setViewportSize(viewport);
    await page.goto("/connexion");

    await expect(page.getByRole("heading", { name: "Choisissez un rôle" })).toBeVisible();
    await expect(page.locator("button[name=role]")).toHaveCount(4);
    await expect(page.getByLabel("Mot de passe")).toHaveCount(0);
    await expect(page.getByText("Démonstration, données fictives")).toBeVisible();
    await expect(page.getByRole("button", { name: "Changer de rôle" })).toHaveCount(0);
    await sansDefilementHorizontal(page);

    await entrer(page, "Directrice");
    await expect(page.getByRole("button", { name: "Changer de rôle" })).toBeVisible();
    await sansDefilementHorizontal(page);
  });
}

test("la directrice voit tout, et ses réglages ne s'enregistrent pas", async ({ page }) => {
  await entrer(page, "Directrice");
  await expect(onglets(page)).toHaveText([
    "Suivi", "À évaluer", "Fiches", "Carte", "Quotas", "Équipe", "Messages", "Réglages",
  ]);
  await expect(page.getByText("Aucune fiche cette semaine.")).toHaveCount(0);
  await bandeauPartout(page);
  await exporter(page);

  const reglages = `${base(page)}/reglages?partie=`;
  await page.goto(`${reglages}controles`);
  const duree = page.getByRole("form", { name: "Durée minimale" });
  await duree.getByRole("button", { name: "Enregistrer" }).click();
  await page.getByRole("button", { name: "Enregistrer et recalculer" }).click();
  await expect(refus(page)).toBeVisible();

  await page.goto(`${reglages}variables`);
  await page.getByRole("button", { name: /Importer/ }).click();
  await expect(refus(page)).toBeVisible();

  await page.goto(`${reglages}niveaux`);
  await page.getByRole("button", { name: "Agent", exact: true }).click();
  const droit = page.getByRole("checkbox", { name: "Gérer les membres" });
  await droit.click();
  await expect(refus(page)).toBeVisible();
  await expect(droit).not.toBeChecked();

  await page.goto(`${reglages}synchro`);
  await page.getByRole("button", { name: "Lancer la synchro" }).click();
  await page.getByRole("button", { name: "Lancer", exact: true }).click();
  await expect(refus(page)).toBeVisible();
});

test("le superviseur voit les deux équipes, sans rien décider", async ({ page }) => {
  await entrer(page, "Superviseur");
  await expect(onglets(page)).toHaveText([
    "Suivi", "À évaluer", "Fiches", "Carte", "Quotas", "Équipe", "Messages", "Réglages",
  ]);
  await bandeauPartout(page);
  await exporter(page);

  await page.goto(`${base(page)}/equipe`);
  for (const nom of ["carine", "moussa.c", "codjo", "aicha", "rachid.b"]) {
    await expect(page.getByText(nom, { exact: true }).first()).toBeVisible();
  }

  await page.goto(`${base(page)}/a-evaluer`);
  await page.getByRole("button", { name: "Valider la fiche" }).click();
  await expect(refus(page)).toBeVisible();
  await expect(page.getByRole("heading", { name: "À évaluer" })).toBeVisible();

  await page.goto(`${base(page)}/messages`);
  await page.getByRole("button", { name: "Écrire un message" }).click();
  await page.getByLabel("Titre").fill("Bonjour");
  await page.getByRole("textbox").last().fill("Bonjour à tous");
  await page.getByRole("button", { name: "Envoyer" }).click();
  await expect(refus(page)).toBeVisible();
});

test("la contrôleuse voit la fiche de Codjo signalée, et ne peut pas la rejeter", async ({
  page,
}) => {
  await entrer(page, "Contrôleuse");
  await bandeauPartout(page);
  await page.goto(`${base(page)}/fiches`);
  await expect(page.getByRole("link", { name: "Exporter vers Excel" })).toHaveCount(0);

  await ouvrirLaFicheDeCodjo(page);
  await expect(page.getByRole("list", { name: "Problèmes" }).getByRole("listitem")).toHaveText([
    /Durée trop courte.*3 minutes, minimum 15/,
    /Hors zone.*À 400 m de la zone Cadjèhoun/,
  ]);

  await page.getByRole("button", { name: "Rejeter" }).click();
  await page.getByLabel("Pourquoi la rejeter ?").fill("Trop court");
  await page.getByRole("button", { name: "Confirmer le rejet" }).click();
  await expect(refus(page)).toBeVisible();
});

test("l'agent voit seulement ses fiches, puis change de rôle", async ({ page, context }) => {
  await entrer(page, "Agent");
  await expect(onglets(page)).toHaveText(["Suivi", "Fiches", "Carte", "Quotas", "Messages"]);
  await bandeauPartout(page);
  await page.goto(`${base(page)}/fiches`);
  const liste = page.getByRole("list", { name: "Liste des fiches" });
  await expect(liste.getByRole("listitem").filter({ hasText: "codjo" }).first()).toBeVisible();
  await expect(liste.getByRole("listitem").filter({ hasNotText: "codjo" })).toHaveCount(0);
  // Même sans bouton, l'adresse de l'export mène au message.
  await page.goto(`${base(page)}/fiches/export`);
  await expect(refus(page)).toBeVisible();

  await page.getByRole("button", { name: "Changer de rôle" }).click();
  await expect(page).toHaveURL(/\/connexion$/);
  expect((await context.cookies()).map((c) => c.name)).not.toContain("osm_jeton");
  await page.getByRole("button", { name: /^Superviseur/ }).click();
  await expect(onglets(page).filter({ hasText: "Équipe" })).toBeVisible();
});

test("une session fermée par la remise à zéro est expliquée", async ({ page, context }) => {
  await context.addCookies([
    { name: "osm_jeton", value: "jeton-perime", url: "http://localhost:3002" },
  ]);

  await page.goto("/");

  await expect(page.getByText("ou la démonstration a été remise à zéro")).toBeVisible();
  await expect(page.locator("button[name=role]")).toHaveCount(4);
});

test("Mon compte s'ouvre, et le changement de mot de passe est refusé sur la page", async ({
  page,
}) => {
  await entrer(page, "Directrice");
  await page.getByRole("link", { name: "Mon compte" }).click();
  await page.getByLabel("Mot de passe actuel").fill("Peu-importe-1");
  await page.getByLabel(/^Nouveau mot de passe/).fill("Autre-mot-de-passe-3");
  await page.getByLabel("Confirmez le nouveau mot de passe").fill("Autre-mot-de-passe-3");
  await page.getByRole("button", { name: "Changer le mot de passe" }).click();
  await expect(refus(page)).toBeVisible();
});
