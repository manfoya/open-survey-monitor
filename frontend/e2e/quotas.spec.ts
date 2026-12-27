import { expect, test } from "./base";
import { fichesDe, sansDefilementHorizontal, seConnecter, TAILLES } from "./outils";

test("créer un quota sans code, fixer et supprimer un objectif, désactiver", async ({
  page,
  request,
}) => {
  const { enqueteId } = await fichesDe(request, "q.directrice");
  await seConnecter(page, "q.chef");
  await page.goto(`/enquetes/${enqueteId}/quotas`);
  const femmes = page.getByRole("region", { name: "Femmes fictives" });
  // Son objectif, dépassé, et fixé par quelqu'un d'autre.
  await expect(femmes).toContainText("Sexe : Femme");
  await expect(femmes).toContainText("Votre objectif");
  await expect(femmes).toContainText("3 sur 2 (150 %)");
  await expect(femmes).toContainText("Dépassé de 1");
  await expect(femmes.getByRole("button", { name: "Changer" })).toHaveCount(0);
  // Créé par la directrice.
  await expect(femmes.getByRole("button", { name: "Désactiver" })).toHaveCount(0);

  const dialogue = page.getByRole("dialog");
  await page.getByRole("button", { name: "Créer un quota" }).click();
  await dialogue.getByLabel("Nom du quota").fill("Femmes âgées");
  const premiere = dialogue.getByRole("group", { name: "Condition 1" });
  await premiere.getByLabel("Question").selectOption("Sexe");
  await premiere.getByLabel("Réponse").selectOption("Femme");
  await dialogue.getByRole("button", { name: "Ajouter une condition" }).click();
  const seconde = dialogue.getByRole("group", { name: "Condition 2" });
  await seconde.getByLabel("Question").selectOption("Âge");
  await seconde.getByLabel("Comparaison").selectOption({ label: "au moins" });
  await seconde.getByLabel("Valeur").fill("60");
  await dialogue.getByRole("button", { name: "Créer", exact: true }).click();
  await expect(dialogue).toHaveCount(0);

  const ages = page.getByRole("region", { name: "Femmes âgées" });
  await expect(ages).toContainText("Sexe : Femme et Âge : 60 ou plus");
  // Sans objectif à soi : des nombres, sans pourcentage.
  await expect(ages).toContainText("0 fiche valide, 0 à évaluer");
  await expect(ages).not.toContainText("%");

  await ages.getByRole("button", { name: "Fixer un objectif" }).click();
  await dialogue.getByLabel("Personne").selectOption("q.agent");
  await dialogue.getByLabel("Nombre de fiches visé").fill("5");
  await dialogue.getByRole("button", { name: "Fixer" }).click();
  const agent = ages.getByRole("listitem", { name: "q.agent" });
  await expect(agent).toContainText("0 sur 5 (0 %)");
  await agent.getByRole("button", { name: "Changer" }).click();
  await dialogue.getByLabel("Nombre de fiches visé").fill("8");
  await dialogue.getByRole("button", { name: "Enregistrer" }).click();
  await expect(agent).toContainText("0 sur 8");
  await agent.getByRole("button", { name: "Supprimer" }).click();
  await dialogue.getByRole("button", { name: "Oui, supprimer" }).click();
  await expect(agent).toHaveCount(0);

  await ages.getByRole("button", { name: "Désactiver" }).click();
  await dialogue.getByRole("button", { name: "Oui, désactiver" }).click();
  await expect(ages.getByText("Désactivé", { exact: true })).toBeVisible();
  await expect(ages.getByRole("button", { name: "Réactiver" })).toBeVisible();
});

test("sans le droit : on lit ; enquête sans quota", async ({ page, request }) => {
  const { enqueteId } = await fichesDe(request, "q.directrice");
  await seConnecter(page, "q.agent");
  await page.goto(`/enquetes/${enqueteId}/quotas`);
  await expect(page.getByRole("region", { name: "Femmes fictives" })).toContainText(
    "3 fiches valides, 0 à évaluer",
  );
  await expect(page.getByRole("main").getByRole("button")).toHaveCount(0);

  const vide = await fichesDe(request, "v.directrice");
  await page.context().clearCookies();
  await seConnecter(page, "v.directrice");
  await page.goto(`/enquetes/${vide.enqueteId}/quotas`);
  await expect(page.getByText("Aucun quota.")).toBeVisible();
  await expect(page.getByText("importez les variables")).toBeVisible();
});

for (const { nom, viewport } of TAILLES) {
  test.describe(nom, () => {
    test.use({ viewport });

    test("les quotas tiennent dans l'écran, au clavier aussi", async ({ page, request }) => {
      const { enqueteId } = await fichesDe(request, "q.directrice");
      await seConnecter(page, "q.directrice");
      await page.goto(`/enquetes/${enqueteId}/quotas`);
      await sansDefilementHorizontal(page);
      await page.getByRole("button", { name: "Créer un quota" }).press("Enter");
      await expect(page.getByRole("dialog").getByLabel("Nom du quota")).toBeFocused();
      await page.keyboard.press("Escape");
      await expect(page.getByRole("dialog")).toHaveCount(0);
    });
  });
}
