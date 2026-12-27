import { type APIRequestContext } from "@playwright/test";

import { expect, test } from "./base";
import { fichesDe, sansDefilementHorizontal, seConnecter, TAILLES } from "./outils";

const numero = (id: number) => String(id).padStart(4, "0");

async function decisions(request: APIRequestContext, fiche: string) {
  const { base, headers, id } = await fichesDe(request, "d.directrice");
  const detail = await (await request.get(`${base}/soumissions/${id(fiche)}`, { headers })).json();
  return detail.decisions.map((d: { decision: string; username: string }) => [
    d.username,
    d.decision,
  ]);
}

test.describe.serial("décider", () => {
  test("valider, puis passer à la suivante ; rejeter avec un motif", async ({ page, request }) => {
    const { enqueteId, id } = await fichesDe(request, "d.directrice");
    await seConnecter(page, "d.chef");
    await page.goto(`/enquetes/${enqueteId}/a-evaluer`);
    const liste = page.getByRole("region", { name: "Fiches à évaluer" });
    const fiche = page.getByRole("region", { name: "Fiche choisie" });
    await expect(liste.getByRole("listitem")).toHaveCount(6);
    await expect(fiche.getByRole("heading", { name: numero(id("d-1")) })).toBeVisible();

    await fiche.getByRole("button", { name: "Valider la fiche" }).click();
    await expect(fiche.getByRole("heading", { name: numero(id("d-2")) })).toBeVisible();
    await expect(fiche.getByRole("status")).toContainText(numero(id("d-1")));
    await expect(liste.getByRole("listitem")).toHaveCount(5);

    await fiche.getByRole("button", { name: "Rejeter" }).click();
    const confirmer = fiche.getByRole("button", { name: "Confirmer le rejet" });
    await expect(confirmer).toBeDisabled();
    await fiche.getByLabel("Pourquoi la rejeter ?").fill("   ");
    await expect(confirmer).toBeDisabled();
    await fiche.getByLabel("Pourquoi la rejeter ?").fill("Motif fictif");
    await confirmer.click();
    await expect(fiche.getByRole("heading", { name: numero(id("d-3")) })).toBeVisible();
    expect(await decisions(request, "d-2")).toEqual([["d.chef", "rejetee"]]);
  });

  test("un double appui n'envoie qu'une décision", async ({ page, request }) => {
    const { enqueteId, id } = await fichesDe(request, "d.directrice");
    await seConnecter(page, "d.chef");
    await page.goto(`/enquetes/${enqueteId}/a-evaluer`);
    const fiche = page.getByRole("region", { name: "Fiche choisie" });

    await fiche.getByRole("button", { name: "Valider la fiche" }).dblclick();
    await expect(fiche.getByRole("heading", { name: numero(id("d-4")) })).toBeVisible();
    await page.waitForLoadState("networkidle");
    expect(await decisions(request, "d-3")).toEqual([["d.chef", "validee"]]);
    expect(await decisions(request, "d-4")).toEqual([]);
  });

  test("fiche changée entre-temps : le dire et la recharger", async ({ page, request }) => {
    const { enqueteId, base, headers, id } = await fichesDe(request, "d.directrice");
    await seConnecter(page, "d.chef");
    // Sans la fiche dans l'adresse : elle doit pourtant rester à l'écran.
    await page.goto(`/enquetes/${enqueteId}/a-evaluer`);
    const fiche = page.getByRole("region", { name: "Fiche choisie" });
    await expect(fiche.getByRole("heading", { name: numero(id("d-4")) })).toBeVisible();

    const adresse = `${base}/soumissions/${id("d-4")}`;
    const lue = await (await request.get(adresse, { headers })).json();
    const reponse = await request.post(`${adresse}/decisions`, {
      headers,
      data: { decision: "rejetee", motif: "Entre-temps", version: lue.version },
    });
    expect(reponse.status()).toBe(201);

    await fiche.getByRole("button", { name: "Valider la fiche" }).click();
    await expect(fiche.getByRole("alert")).toContainText("La fiche a changé");
    await expect(fiche.getByRole("heading", { name: numero(id("d-4")) })).toBeVisible();
    await expect(fiche.getByText("Motif : Entre-temps")).toBeVisible();
    expect(await decisions(request, "d-4")).toEqual([["d.directrice", "rejetee"]]);
  });

  test.describe(() => {
    // L'envoi est coupé exprès.
    test.use({ erreursAttendues: /ERR_FAILED.*\/a-evaluer/ });

    test("coupure : la décision n'est pas enregistrée, on réessaie", async ({ page, request }) => {
      const { enqueteId, id } = await fichesDe(request, "d.directrice");
      await seConnecter(page, "d.chef");
      await page.goto(`/enquetes/${enqueteId}/a-evaluer?fiche=${id("d-5")}`);
      const fiche = page.getByRole("region", { name: "Fiche choisie" });
      const valider = fiche.getByRole("button", { name: "Valider la fiche" });
      await expect(valider).toBeVisible();

      await page.route("**/*", (route) =>
        route.request().method() === "POST" ? route.abort() : route.continue(),
      );
      await valider.click();
      await expect(fiche.getByRole("alert")).toHaveText("Décision non enregistrée, réessayez.");
      expect(await decisions(request, "d-5")).toEqual([]);

      await page.unroute("**/*");
      await valider.click();
      await expect(fiche.getByRole("status")).toContainText(numero(id("d-5")));
      expect(await decisions(request, "d-5")).toEqual([["d.chef", "validee"]]);
    });
  });

  test("dans le détail : les boutons suivent les droits", async ({ page, request }) => {
    const { enqueteId, id } = await fichesDe(request, "d.directrice");
    const valider = page.getByRole("button", { name: "Valider la fiche" });
    const rejeter = page.getByRole("button", { name: "Rejeter" });
    await seConnecter(page, "d.chef");
    await page.goto(`/enquetes/${enqueteId}/fiches/${id("d-courte")}`);
    await expect(rejeter).toBeVisible();
    await expect(valider).toHaveCount(0);
    await page.goto(`/enquetes/${enqueteId}/fiches/${id("d-bonne")}`);
    await expect(page.getByText("Aucune décision.")).toBeVisible();
    await expect(rejeter).toHaveCount(0);

    await page.context().clearCookies();
    await seConnecter(page, "d.directrice");
    await page.goto(`/enquetes/${enqueteId}/fiches/${id("d-bonne")}`);
    await expect(rejeter).toBeVisible();
    await page.goto(`/enquetes/${enqueteId}/fiches/${id("d-courte")}`);
    await valider.click();
    await page.getByLabel("Pourquoi la valider ?").fill("Durée justifiée");
    await page.getByRole("button", { name: "Confirmer la validation" }).click();
    await expect(page.getByText("Décision enregistrée à votre nom.")).toBeVisible();
    await expect(page.getByText("Problèmes acceptés : Durée trop courte.")).toBeVisible();
    await expect(valider).toHaveCount(0);
  });
});

test("sans le droit d'évaluer : ni page ni boutons", async ({ page, request }) => {
  const { enqueteId, id } = await fichesDe(request, "d.directrice");
  await seConnecter(page, "d.agent");
  await page.goto(`/enquetes/${enqueteId}/a-evaluer`);
  await expect(page.getByRole("heading", { name: "Accès refusé" })).toBeVisible();
  await page.goto(`/enquetes/${enqueteId}/fiches/${id("d-6")}`);
  await expect(page.getByRole("heading", { name: /Fiche/ })).toBeVisible();
  await expect(page.getByRole("button", { name: "Valider la fiche" })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Rejeter" })).toHaveCount(0);
});

test("enquête terminée : on lit sans décider ; liste vide", async ({ page }) => {
  await seConnecter(page, "c.directrice");
  await page.getByRole("link", { name: "À évaluer", exact: true }).click();
  await expect(page.getByText("Enquête terminée : lecture seule.")).toBeVisible();
  await expect(page.getByRole("region", { name: "Fiche choisie" }).getByRole("heading", { name: /Fiche/ }))
    .toBeVisible();
  await expect(page.getByRole("button", { name: "Valider la fiche" })).toHaveCount(0);

  await page.context().clearCookies();
  await seConnecter(page, "v.directrice");
  await page.getByRole("link", { name: "À évaluer", exact: true }).click();
  await expect(page.getByText("Aucune fiche à évaluer.")).toBeVisible();
});

for (const { nom, viewport } of TAILLES) {
  test.describe(nom, () => {
    test.use({ viewport });

    test("liste et fiche, au clavier aussi", async ({ page, request }) => {
      const { enqueteId, id } = await fichesDe(request, "t.directrice");
      await seConnecter(page, "t.directrice");
      await page.goto(`/enquetes/${enqueteId}/a-evaluer`);
      const liste = page.getByRole("region", { name: "Fiches à évaluer" });
      const fiche = page.getByRole("region", { name: "Fiche choisie" });
      await expect(liste).toBeVisible();
      await expect(fiche).toBeVisible({ visible: nom !== "téléphone" });
      await sansDefilementHorizontal(page);

      await liste.getByRole("link", { name: new RegExp(numero(id("t-sans-gps2"))) }).press("Enter");
      await expect(fiche.getByRole("heading", { name: numero(id("t-sans-gps2")) })).toBeVisible();
      await expect(liste).toBeVisible({ visible: nom !== "téléphone" });
      await expect(fiche.getByRole("button", { name: "Valider la fiche" })).toBeVisible();
      await sansDefilementHorizontal(page);
      // Le motif se saisit et s'abandonne au clavier, sans rien envoyer.
      await fiche.getByRole("button", { name: "Rejeter" }).press("Enter");
      await expect(fiche.getByLabel("Pourquoi la rejeter ?")).toBeFocused();
      await fiche.getByRole("button", { name: "Annuler" }).press("Enter");
      if (nom === "téléphone") {
        await fiche.getByRole("link", { name: "← La liste à évaluer" }).click();
        await expect(liste).toBeVisible();
      }
    });
  });
}
