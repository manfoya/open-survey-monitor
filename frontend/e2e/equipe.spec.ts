import { expect, test } from "./base";
import { fichesDe, sansDefilementHorizontal, seConnecter, TAILLES } from "./outils";

test("ajouter, modifier, affecter une zone et retirer", async ({ page, request }) => {
  const { enqueteId } = await fichesDe(request, "e.directrice");
  await seConnecter(page, "e.chef");
  await page.goto(`/enquetes/${enqueteId}/equipe`);
  const liste = page.getByRole("list", { name: "Liste de l'équipe" });
  await expect(liste.getByRole("listitem")).toHaveCount(2);
  await expect(liste.getByRole("listitem").filter({ hasText: "e.agent" })).toContainText(
    "Quartier Fictif",
  );

  const dialogue = page.getByRole("dialog");
  await page.getByRole("button", { name: "Ajouter une personne" }).click();
  await dialogue.getByLabel("Identifiant du compte").fill("personne.inconnue");
  await dialogue.getByLabel("Niveau").selectOption("Enquêteur");
  await dialogue.getByLabel("Chef").selectOption({ label: "e.chef, Chef d'équipe" });
  await expect(dialogue).toContainText("contrôles de toutes les fiches sont recalculés (5 fiches)");
  await dialogue.getByRole("button", { name: "Ajouter", exact: true }).click();
  await expect(dialogue.getByRole("alert")).toHaveText(
    "Aucun compte avec cet identifiant. Demandez à l'administrateur de le créer.",
  );

  // Un code réservé, un code libre qui a des fiches.
  await dialogue.getByLabel("Identifiant du compte").fill("e.nouveau");
  await dialogue.getByLabel("Code agent", { exact: true }).selectOption("autre");
  await dialogue.getByLabel("Autre code agent").fill("001");
  await expect(dialogue).toContainText("Ce code est réservé à e.agent.");
  await dialogue.getByRole("button", { name: "Ajouter", exact: true }).click();
  await expect(dialogue.getByRole("alert")).toHaveText("Ce code agent est déjà réservé.");
  await dialogue.getByLabel("Code agent", { exact: true }).selectOption("050");
  await expect(dialogue).toContainText("Ce code a déjà 3 fiches");
  await dialogue.getByRole("button", { name: "Ajouter", exact: true }).click();
  await expect(dialogue).toHaveCount(0);
  const nouveau = liste.getByRole("listitem").filter({ hasText: "e.nouveau" });
  await expect(nouveau).toContainText("050");
  await expect(nouveau).toContainText("3 fiches");

  await nouveau.getByRole("link").click();
  await expect(page.getByRole("heading", { name: "e.nouveau" })).toBeVisible();
  await page.getByRole("button", { name: "Affecter une zone" }).click();
  await dialogue.getByLabel("Zone").selectOption("Quartier Fictif");
  await dialogue.getByLabel("Du (facultatif)").fill("2026-03-02");
  await dialogue.getByLabel("Au (facultatif)").fill("2026-03-01");
  await dialogue.getByRole("button", { name: "Affecter" }).click();
  await expect(dialogue.getByRole("alert")).toHaveText("La fin précède le début.");
  await dialogue.getByLabel("Au (facultatif)").fill("2026-03-31");
  await dialogue.getByRole("button", { name: "Affecter" }).click();
  const affectation = page.getByRole("listitem", { name: "Quartier Fictif" });
  await expect(affectation).toContainText("du 2 mars 2026 au 31 mars 2026");
  await affectation.getByRole("button", { name: "Annuler l'affectation" }).click();
  await dialogue.getByRole("button", { name: "Oui, annuler" }).click();
  await expect(affectation).toContainText("annulée");

  // Le chef n'est pas le responsable principal : un code qui a des fiches ne bouge pas.
  await page.getByRole("button", { name: "Modifier" }).click();
  await dialogue.getByLabel("Code agent", { exact: true }).selectOption("");
  await expect(dialogue).toContainText("seul le responsable principal peut le changer");
  await dialogue.getByRole("button", { name: "Enregistrer" }).click();
  await expect(dialogue.getByRole("alert")).toContainText("Ce code a des soumissions");
  await dialogue.getByRole("button", { name: "Annuler" }).click();

  await page.getByRole("button", { name: "Retirer de l'enquête" }).click();
  await dialogue.getByRole("button", { name: "Oui, retirer" }).click();
  await expect(page).toHaveURL(new RegExp(`/enquetes/${enqueteId}/equipe$`));
  await expect(liste.getByRole("listitem")).toHaveCount(2);
});

test("le responsable principal change un code après confirmation", async ({ page, request }) => {
  const { enqueteId } = await fichesDe(request, "e.directrice");
  await seConnecter(page, "e.directrice");
  await page.goto(`/enquetes/${enqueteId}/equipe`);
  await page.getByRole("link", { name: /e\.agent/ }).click();
  const dialogue = page.getByRole("dialog");
  await page.getByRole("button", { name: "Modifier" }).click();
  await dialogue.getByLabel("Code agent", { exact: true }).selectOption("autre");
  await dialogue.getByLabel("Autre code agent").fill("002");
  await dialogue.getByRole("button", { name: "Enregistrer" }).click();
  await dialogue.getByLabel(/Je confirme le changement pour 2 fiches/).check();
  await dialogue.getByRole("button", { name: "Enregistrer" }).click();
  await expect(dialogue).toHaveCount(0);
  await expect(page.getByRole("definition").filter({ hasText: "002" })).toBeVisible();
});

test("sans les droits : pas de page, pas de zones ; enquête terminée en lecture", async ({
  page,
  request,
}) => {
  const { enqueteId } = await fichesDe(request, "e.directrice");
  await seConnecter(page, "e.agent");
  await page.goto(`/enquetes/${enqueteId}/equipe`);
  await expect(page.getByRole("heading", { name: "Accès refusé" })).toBeVisible();

  const close = await fichesDe(request, "c.directrice");
  await page.context().clearCookies();
  await seConnecter(page, "c.directrice");
  await page.goto(`/enquetes/${close.enqueteId}/equipe`);
  await expect(page.getByRole("button", { name: "Ajouter une personne" })).toHaveCount(0);
  await page.getByRole("link", { name: /c\.agent/ }).click();
  await expect(page.getByRole("heading", { name: "Ses zones" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Modifier" })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Affecter une zone" })).toHaveCount(0);
});

for (const { nom, viewport } of TAILLES) {
  test.describe(nom, () => {
    test.use({ viewport });

    test("l'équipe tient dans l'écran, au clavier aussi", async ({ page, request }) => {
      const { enqueteId } = await fichesDe(request, "e.directrice");
      await seConnecter(page, "e.directrice");
      await page.goto(`/enquetes/${enqueteId}/equipe`);
      await sansDefilementHorizontal(page);
      await page.getByRole("button", { name: "Ajouter une personne" }).press("Enter");
      await expect(page.getByRole("dialog").getByLabel("Identifiant du compte")).toBeFocused();
      await page.keyboard.press("Escape");
      await expect(page.getByRole("dialog")).toHaveCount(0);
      await page.getByRole("link", { name: /^e\.chef/ }).press("Enter");
      await expect(page.getByRole("heading", { name: "e.chef" })).toBeVisible();
      await sansDefilementHorizontal(page);
    });
  });
}
