import type { Page } from "@playwright/test";

import { expect, test } from "./base";
import { fichesDe, lundiDernier, sansDefilementHorizontal, seConnecter, TAILLES } from "./outils";

const PARTIES = ["Contrôles", "Variables", "Zones", "Niveaux", "Synchro", "Exports"];

async function ouvrir(page: Page, enqueteId: number, partie: string) {
  await page.goto(`/enquetes/${enqueteId}/reglages?partie=${partie}`);
}

const confirmerLeRecalcul = async (page: Page) => {
  const dialogue = page.getByRole("dialog");
  await expect(dialogue).toContainText("contrôles de toutes les fiches sont recalculés (3 fiches)");
  await expect(dialogue).toContainText("Les rejets faits à la main restent.");
  await dialogue.getByRole("button", { name: "Enregistrer et recalculer" }).click();
  await expect(dialogue).toHaveCount(0);
};

/** Un fond de carte vide, sans appel à OpenStreetMap. */
const sansFond = (page: Page) =>
  page.route(/tile\.openstreetmap\.org/, (r) => r.fulfill({ body: "", contentType: "image/png" }));

test("les contrôles : confirmer avant de recalculer, prévenir avant de quitter", async ({
  page,
  request,
}) => {
  const { enqueteId, base, headers } = await fichesDe(request, "r.directrice");
  const invalides = async () =>
    (await (await request.get(`${base}/soumissions/nombres`, { headers })).json()).invalides;
  await seConnecter(page, "r.directrice");
  await ouvrir(page, enqueteId, "controles");
  const parties = page.getByRole("navigation", { name: "Parties des réglages" }).getByRole("link");
  await expect(parties).toHaveText(PARTIES);

  const duree = page.getByRole("form", { name: "Durée minimale" });
  await duree.getByLabel("Contrôle activé").check();
  await duree.getByLabel("Durée minimale, en minutes").fill("15");
  await expect(duree.getByText("Changements non enregistrés.")).toBeVisible();

  // Quitter : on demande, et on reste si la personne le veut.
  let question = "";
  page.once("dialog", (d) => {
    question = d.message();
    d.dismiss();
  });
  await parties.filter({ hasText: "Variables" }).click();
  expect(question).toContain("pas enregistrés");
  await expect(page).toHaveURL(/partie=controles/);
  await expect(duree.getByLabel("Durée minimale, en minutes")).toHaveValue("15");

  // Annuler la confirmation n'enregistre rien.
  await duree.getByRole("button", { name: "Enregistrer" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Annuler" }).click();
  expect(await invalides()).toBe(0);
  await duree.getByRole("button", { name: "Enregistrer" }).click();
  await confirmerLeRecalcul(page);
  await expect(duree.getByText("Enregistré.")).toBeVisible();
  expect(await invalides()).toBe(1);

  const jours = page.getByRole("form", { name: "Jours interdits" });
  await jours.getByLabel("dimanche").check();
  await jours.getByLabel("Date à interdire").fill("2026-05-01");
  await jours.getByRole("button", { name: "Ajouter la date" }).click();
  await jours.getByRole("button", { name: "Enregistrer" }).click();
  await confirmerLeRecalcul(page);
  await page.reload();
  await expect(jours.getByLabel("dimanche")).toBeChecked();
  await expect(jours.getByText("1 mai 2026")).toBeVisible();
  // Plus rien à enregistrer : on quitte sans question.
  await parties.filter({ hasText: "Variables" }).click();
  await expect(page).toHaveURL(/partie=variables/);
});

test("les variables : fonction, valeurs de statut reçues, importantes", async ({
  page,
  request,
}) => {
  const { enqueteId, base, headers } = await fichesDe(request, "r.directrice");
  await seConnecter(page, "r.directrice");
  await ouvrir(page, enqueteId, "variables");

  // La source n'est pas réglée : on le dit.
  await page.getByRole("button", { name: "Importer les variables depuis la source" }).click();
  await expect(page.getByRole("alert").filter({ hasText: "lecture des variables" })).toBeVisible();

  const liste = page.getByRole("list", { name: "Liste des variables" });
  await liste.getByRole("link", { name: /Résultat de la visite/ }).click();
  const reglage = page.getByRole("form", { name: "Réglage de la variable" });
  await reglage.getByLabel("Fonction").selectOption({ label: "Statut de la fiche" });
  await reglage.getByRole("button", { name: "Enregistrer" }).click();
  await confirmerLeRecalcul(page);
  await reglage.getByLabel("Valeur « 01 » (2 fiches)").selectOption("Complet");
  await reglage.getByLabel("Valeur « 02 » (1 fiche)").selectOption("Refus");
  await reglage.getByRole("button", { name: "Enregistrer" }).click();
  await confirmerLeRecalcul(page);
  await expect(reglage.getByText("Enregistré.")).toBeVisible();
  const nombres = await (await request.get(`${base}/soumissions/nombres`, { headers })).json();
  expect(nombres.refus).toBe(1);

  // Un libellé seul ne demande rien.
  await reglage.getByLabel("Libellé").fill("Issue de la visite");
  await reglage.getByRole("button", { name: "Enregistrer" }).click();
  await expect(page.getByRole("heading", { name: "Issue de la visite" })).toBeVisible();
  await expect(page.getByRole("dialog")).toHaveCount(0);

  const importantes = page.getByRole("form", { name: "Variables importantes" });
  await importantes.getByLabel("Ajouter une variable").selectOption("Âge");
  await importantes
    .getByRole("listitem", { name: "Âge" })
    .getByRole("button", { name: "Monter" })
    .click();
  await importantes.getByRole("button", { name: "Enregistrer" }).click();
  await expect(importantes.getByText("Enregistré.")).toBeVisible();
  await page.reload();
  await expect(importantes.getByRole("listitem")).toHaveText([/^Âge/, /^Sexe/]);
});

test("les zones : créer en touchant la carte, modifier, affecter, supprimer", async ({
  page,
  request,
}) => {
  const { enqueteId } = await fichesDe(request, "r.directrice");
  await sansFond(page);
  await seConnecter(page, "r.chef");
  await page.goto(`/enquetes/${enqueteId}/reglages`);
  const parties = page.getByRole("navigation", { name: "Parties des réglages" }).getByRole("link");
  await expect(parties).toHaveText(["Zones"]);

  await page.getByRole("link", { name: "Nouvelle zone" }).click();
  const forme = page.getByRole("form", { name: "Zone" });
  const carte = page.getByRole("region", { name: "Carte de la zone" });
  await expect(carte.getByRole("link", { name: "OpenStreetMap" })).toBeVisible();
  await carte.click({ position: { x: 120, y: 120 } });
  await expect(forme.getByLabel("Latitude")).not.toHaveValue("");
  await forme.getByLabel("Latitude").fill("6,36");
  await forme.getByLabel("Longitude").fill("2.39");
  await forme.getByLabel("Nom de la zone").fill("Marché Fictif");
  await forme.getByRole("button", { name: "Enregistrer" }).click();
  await expect(page.getByRole("heading", { name: "Marché Fictif" })).toBeVisible();

  await forme.getByLabel("Rayon, en mètres").fill("800");
  await forme.getByRole("button", { name: "Enregistrer" }).click();
  await confirmerLeRecalcul(page);
  await expect(page.getByRole("list").getByText("Rayon : 800 m")).toBeVisible();

  const dialogue = page.getByRole("dialog");
  await page.getByRole("button", { name: "Supprimer la zone" }).click();
  await dialogue.getByRole("button", { name: "Oui, supprimer" }).click();
  await expect(page.getByText("Aucune zone.")).toBeVisible();

  // Une zone affectée ne se supprime plus. Le chef n'a personne sous lui.
  await page.context().clearCookies();
  await seConnecter(page, "r.directrice");
  await page.goto(`/enquetes/${enqueteId}/reglages?partie=zones&zone=nouvelle`);
  await forme.getByLabel("Latitude").fill("6.36");
  await forme.getByLabel("Longitude").fill("2.39");
  await forme.getByLabel("Nom de la zone").fill("Gare Fictive");
  await forme.getByRole("button", { name: "Enregistrer" }).click();
  await page.getByRole("button", { name: "Affecter une personne" }).click();
  await dialogue.getByLabel("Personne").selectOption("r.agent");
  await dialogue.getByRole("button", { name: "Affecter" }).click();
  await expect(page.getByRole("listitem", { name: "r.agent" })).toContainText("sans dates");
  await expect(page.getByRole("button", { name: "Supprimer la zone" })).toHaveCount(0);
});

test("les niveaux et droits, dont l'export", async ({ page, request }) => {
  const { enqueteId, base, headers } = await fichesDe(request, "r.directrice");
  await seConnecter(page, "r.directrice");
  await ouvrir(page, enqueteId, "niveaux");
  await page.getByRole("button", { name: "Chef d'équipe", exact: true }).click();
  const droits = page.getByRole("group", { name: "Droits du niveau Chef d'équipe" });
  const exporter = droits.getByRole("checkbox", { name: "Exporter les fiches" });
  await expect(exporter).toHaveAttribute("aria-checked", "false");
  await exporter.press("Space");
  await expect(exporter).toHaveAttribute("aria-checked", "true");
  const niveaux = await (await request.get(`${base}/niveaux`, { headers })).json();
  expect(niveaux[1].droits).toEqual(["gerer_zones", "exporter_fiches"]);
});

test("la synchro : historique, fiches illisibles, suppressions, planification", async ({
  page,
  request,
}) => {
  const { enqueteId } = await fichesDe(request, "r.directrice");
  await seConnecter(page, "r.directrice");
  await ouvrir(page, enqueteId, "synchro");
  const historique = page.getByRole("list", { name: "Dernières synchros" });
  await historique.getByText("Fiches illisibles (1)").click();
  await expect(historique).toContainText("fiche-cassee : Variable AGE illisible.");

  const automatique = page.getByRole("form", { name: "Synchro automatique" });
  await automatique.getByLabel("Fréquence").selectOption({ label: "Toutes les heures" });
  await automatique.getByRole("button", { name: "Enregistrer" }).click();
  await page.reload();
  await expect(automatique.getByLabel("Fréquence")).toHaveValue("60");

  const dialogue = page.getByRole("dialog");
  await page.getByRole("button", { name: "Accepter 12 suppressions" }).click();
  await expect(dialogue).toContainText("marquées supprimées");
  await dialogue.getByRole("button", { name: "Oui, accepter et relancer" }).click();
  await expect(page.getByText("Synchro demandée, en cours de traitement…")).toBeVisible();
  await expect(page.getByRole("button", { name: "Lancer la synchro" })).toHaveCount(0);
});

test("la trace des exports, pour le premier niveau seulement", async ({ page, request }) => {
  const { enqueteId, base, headers } = await fichesDe(request, "r.directrice");
  await seConnecter(page, "r.directrice");
  await ouvrir(page, enqueteId, "exports");
  await expect(page.getByText("Aucun export.")).toBeVisible();
  await request.get(`${base}/soumissions/export.xlsx?du=${lundiDernier()}&etat=valide`, { headers });
  await page.reload();
  const trace = page.getByRole("list", { name: "Trace des exports" });
  await expect(trace).toContainText("r.directrice");
  await expect(trace).toContainText("État : Valide ; Depuis le");

  await page.context().clearCookies();
  await seConnecter(page, "r.chef");
  await ouvrir(page, enqueteId, "exports");
  await expect(page.getByRole("heading", { name: "Accès refusé" })).toBeVisible();
  await ouvrir(page, enqueteId, "niveaux");
  await expect(page.getByRole("heading", { name: "Accès refusé" })).toBeVisible();
});

test("enquête terminée : on lit les réglages sans rien changer", async ({ page, request }) => {
  const { enqueteId } = await fichesDe(request, "c.directrice");
  await sansFond(page);
  await seConnecter(page, "c.directrice");
  for (const partie of ["controles", "variables", "zones", "niveaux", "synchro"]) {
    await ouvrir(page, enqueteId, partie);
    await expect(page.getByRole("heading", { name: "Réglages" })).toBeVisible();
    await expect(page.getByRole("main").getByRole("button", { name: "Enregistrer" })).toHaveCount(0);
    await expect(
      page.getByRole("button", { name: /^(Importer|Lancer|Nouvelle|Ajouter|Renommer)/ }),
    ).toHaveCount(0);
  }
  await ouvrir(page, enqueteId, "controles");
  await expect(page.getByLabel("Contrôle activé").first()).toBeDisabled();
});

for (const { nom, viewport } of TAILLES) {
  test.describe(nom, () => {
    test.use({ viewport });

    test("les réglages tiennent dans l'écran, au clavier aussi", async ({ page, request }) => {
      const { enqueteId } = await fichesDe(request, "r.directrice");
      await sansFond(page);
      await seConnecter(page, "r.directrice");
      for (const partie of PARTIES) {
        await page.goto(`/enquetes/${enqueteId}/reglages`);
        await page.getByRole("link", { name: partie, exact: true }).last().press("Enter");
        await expect(page.getByRole("link", { name: partie, exact: true }).last()).toHaveAttribute(
          "aria-current",
          "page",
        );
        await expect(page.getByText("Chargement…")).toHaveCount(0);
        await sansDefilementHorizontal(page);
      }
    });
  });
}
