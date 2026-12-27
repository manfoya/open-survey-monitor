import { readFile } from "node:fs/promises";


import { expect, test } from "./base";
import {
  API,
  fichesDe,
  lundiDernier,
  sansDefilementHorizontal,
  seConnecter,
  TAILLES,
} from "./outils";

const numero = (id: number) => String(id).padStart(4, "0");

test("les filtres restent dans l'adresse", async ({ page, request }) => {
  const { enqueteId, id } = await fichesDe(request, "t.directrice");
  await seConnecter(page, "t.directrice");
  await page.goto(`/enquetes/${enqueteId}/fiches`);
  const liste = page.getByRole("list", { name: "Liste des fiches" });
  const filtres = page.getByRole("form", { name: "Filtres des fiches" });
  await expect(liste.getByRole("listitem")).toHaveCount(50);
  await page.getByRole("link", { name: "Suivantes" }).click();
  await expect(liste.getByRole("listitem")).toHaveCount(1);

  await filtres.getByLabel("Agent").selectOption({ label: "t.agent1" });
  await filtres.getByLabel("Du").fill(lundiDernier());
  await filtres.getByLabel("Au").fill(lundiDernier());
  await filtres.getByRole("button", { name: "Filtrer" }).click();
  await expect(liste.getByRole("listitem")).toHaveCount(4);
  await page.getByRole("link", { name: "À évaluer (1)" }).click();
  await expect(page).toHaveURL(new RegExp(`etat=a_evaluer&agent=\\d+&du=${lundiDernier()}`));
  await expect(liste.getByRole("listitem")).toHaveCount(1);
  await page.reload();
  await expect(filtres.getByLabel("Du")).toHaveValue(lundiDernier());

  // Aller au détail et revenir garde les filtres.
  await liste.getByRole("link", { name: new RegExp(numero(id("t-sans-gps"))) }).click();
  await page.getByRole("link", { name: "← Toutes les fiches" }).click();
  await expect(liste.getByRole("listitem")).toHaveCount(1);

  // Avec son équipe : le chef n'a pas de fiche à lui.
  await page.goto(`/enquetes/${enqueteId}/fiches`);
  await filtres.getByLabel("Agent").selectOption({ label: "t.chef" });
  await filtres.getByRole("button", { name: "Filtrer" }).click();
  await expect(page.getByText("Aucune fiche à afficher.")).toBeVisible();
  await filtres.getByLabel("Avec son équipe").check();
  await filtres.getByRole("button", { name: "Filtrer" }).click();
  await expect(liste.getByRole("listitem").first()).toBeVisible();

  await page.goto(`/enquetes/${enqueteId}/fiches?du=2026-02-02&au=2026-01-01`);
  await expect(page.getByRole("alert").filter({ hasText: "La fin précède le début." })).toBeVisible();
});

test("le détail : problèmes, distance, réponses et recherche", async ({ page, request }) => {
  const { enqueteId, id } = await fichesDe(request, "t.directrice");
  await seConnecter(page, "t.chef");
  await page.goto(`/enquetes/${enqueteId}/fiches/${id("t-loin")}`);
  const problemes = page.getByRole("list", { name: "Problèmes" });
  await expect(problemes).toContainText("Hors zone");
  await expect(problemes).toContainText("À 5,2 km de la zone Quartier Fictif.");
  await expect(page.getByRole("main")).not.toContainText("gps");
  await expect(page.getByRole("link", { name: "Voir sur la Carte" })).toHaveAttribute(
    "href",
    `/enquetes/${enqueteId}/carte?fiche=${id("t-loin")}`,
  );
  await expect(page.getByText("Femme").first()).toBeVisible();
  await expect(page.getByText("remarque t-loin")).toBeHidden();
  await page.getByRole("button", { name: "Voir toutes les réponses" }).click();
  await expect(page.getByText("remarque t-loin")).toBeVisible();
  await page.getByLabel("Chercher dans les réponses").fill("sexe");
  await expect(page.getByText("Femme").filter({ visible: true })).toHaveCount(1);
  await expect(page.getByText("remarque t-loin")).toHaveCount(0);
  await expect(page.getByText("Aucune décision.")).toBeVisible();

  await page.goto(`/enquetes/${enqueteId}/fiches/${id("t-sans-gps")}`);
  await expect(page.getByText("Aucune position reçue.")).toBeVisible();
  await expect(page.getByRole("link", { name: "Voir sur la Carte" })).toHaveCount(0);
});

test("sans variable importante, aucune réponse d'office", async ({ page, request }) => {
  const { enqueteId, id } = await fichesDe(request, "d.directrice");
  await seConnecter(page, "d.directrice");
  await page.goto(`/enquetes/${enqueteId}/fiches/${id("d-bonne")}`);
  await expect(page.getByRole("button", { name: "Voir toutes les réponses" })).toBeVisible();
  await expect(page.getByText("remarque d-bonne")).toBeHidden();
  await expect(page.getByText("Femme")).toBeHidden();
});

test("un agent : ses fiches seulement, sans les contrôles", async ({ page, request }) => {
  const { enqueteId, id } = await fichesDe(request, "t.directrice");
  await seConnecter(page, "t.agent1");
  await page.goto(`/enquetes/${enqueteId}/fiches/${id("t-loin")}`);
  await expect(page.getByRole("heading", { name: /Fiche/ })).toBeVisible();
  await expect(page.getByRole("list", { name: "Problèmes" })).toHaveCount(0);
  await expect(page.getByText("Quartier Fictif.")).toHaveCount(0);

  await page.goto(`/enquetes/${enqueteId}/fiches/${id("t-ok2")}`);
  await expect(page.getByRole("heading", { name: "Fiche introuvable" })).toBeVisible();
  await expect(page.getByText("t-ok2")).toHaveCount(0);
});

for (const { nom, viewport } of TAILLES) {
  test.describe(nom, () => {
    test.use({ viewport });

    test("la liste et le détail tiennent dans l'écran, au clavier aussi", async ({
      page,
      request,
    }) => {
      const { enqueteId } = await fichesDe(request, "t.directrice");
      await seConnecter(page, "t.superviseur");
      await page.goto(`/enquetes/${enqueteId}/fiches`);
      await expect(page.getByRole("list", { name: "Liste des fiches" })).toBeVisible();
      await sansDefilementHorizontal(page);
      await page.getByRole("list", { name: "Liste des fiches" }).getByRole("link").first().press("Enter");
      await page.getByRole("button", { name: "Voir toutes les réponses" }).press("Enter");
      await expect(page.getByLabel("Chercher dans les réponses")).toBeVisible();
      await sansDefilementHorizontal(page);
    });
  });
}

test("l'export Excel suit les filtres, et le jeton reste hors du navigateur", async ({
  page,
  request,
}) => {
  const { enqueteId, headers, base } = await fichesDe(request, "t.directrice");
  await seConnecter(page, "t.directrice");
  const adresses: string[] = [];
  const autorisations: string[] = [];
  page.on("request", (r) => {
    adresses.push(r.url());
    if (r.headers().authorization) autorisations.push(r.url());
  });
  await page.goto(`/enquetes/${enqueteId}/fiches?etat=a_evaluer`);

  const attendu = page.waitForEvent("download");
  await page.getByRole("link", { name: "Exporter vers Excel" }).click();
  const fichier = await attendu;
  expect(fichier.suggestedFilename()).toBe(`enquete-${enqueteId}-fiches.xlsx`);
  const octets = await readFile((await fichier.path())!);
  // Un classeur est une archive zip.
  expect(octets.subarray(0, 2).toString()).toBe("PK");
  expect(autorisations).toEqual([]);
  expect(adresses.filter((a) => a.startsWith(new URL(API).origin))).toEqual([]);
  expect(await page.evaluate(() => document.cookie)).not.toContain("osm_jeton");

  // La trace dit les filtres affichés, et un seul export a été demandé.
  const traces = await (await request.get(`${base}/exports`, { headers })).json();
  expect(traces.total).toBe(1);
  expect(traces.elements[0]).toMatchObject({ filtres: { etat: "a_evaluer" }, fiches: 4 });
});

test("sans le droit d'exporter : ni bouton ni fichier", async ({ page, request }) => {
  const { enqueteId } = await fichesDe(request, "t.directrice");
  await seConnecter(page, "t.chef");
  await page.goto(`/enquetes/${enqueteId}/fiches`);
  await expect(page.getByRole("list", { name: "Liste des fiches" })).toBeVisible();
  await expect(page.getByRole("link", { name: "Exporter vers Excel" })).toHaveCount(0);

  await page.goto(`/enquetes/${enqueteId}/fiches/export`);
  await expect(page).toHaveURL(new RegExp(`/enquetes/${enqueteId}/fiches\\?export=refus$`));
  await expect(page.getByRole("alert").filter({ hasText: "droits" })).toBeVisible();
});

test("pendant un changement de filtre, la page dit qu'elle charge", async ({ page, request }) => {
  const { enqueteId } = await fichesDe(request, "t.directrice");
  await seConnecter(page, "t.directrice");
  await page.goto(`/enquetes/${enqueteId}/fiches`);
  await expect(page.getByRole("list", { name: "Liste des fiches" })).toBeVisible();
  // Une réponse lente.
  await page.route(/etat=refus/, async (route) => {
    await new Promise((fin) => setTimeout(fin, 1500));
    await route.continue();
  });
  await page.getByRole("link", { name: "Refus (1)" }).click();
  await expect(page.getByText("Chargement…")).toBeVisible();
  await expect(page).toHaveURL(/etat=refus/);
  await expect(page.getByText("Chargement…")).toHaveCount(0);
});

test.describe(() => {
  test.use({ viewport: TAILLES[0].viewport });

  test("sur téléphone, les filtres sont repliés et comptés", async ({ page, request }) => {
    const { enqueteId } = await fichesDe(request, "t.directrice");
    await seConnecter(page, "t.directrice");
    for (const chemin of ["fiches", "carte"]) {
      await page.route(/tile\.openstreetmap\.org/, (r) => r.fulfill({ body: "" }));
      await page.goto(`/enquetes/${enqueteId}/${chemin}`);
      const bouton = page.getByRole("button", { name: "Filtres", exact: true });
      const filtrer = page.getByRole("button", { name: "Filtrer", exact: true });
      await expect(filtrer).toBeHidden();
      await bouton.press("Enter");
      await page.getByLabel("Du").fill(lundiDernier());
      await page.getByLabel("Au").fill(lundiDernier(6));
      await filtrer.click();
      await expect(page.getByRole("button", { name: "Filtres : 2 actifs" })).toBeVisible();
      await expect(filtrer).toBeHidden();
      await sansDefilementHorizontal(page);
    }
  });
});
