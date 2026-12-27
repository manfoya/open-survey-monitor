import { expect, test } from "./base";
import { fichesDe, sansDefilementHorizontal, seConnecter, TAILLES } from "./outils";

const PIEGE = '<img src=x onerror="alert(1)"> http://exemple.invalid';

test("écrire à une personne, à un niveau, à tous ; texte jamais interprété", async ({
  page,
  request,
}) => {
  const { enqueteId } = await fichesDe(request, "t.directrice");
  await seConnecter(page, "t.superviseur");
  await page.goto(`/enquetes/${enqueteId}/messages`);
  await expect(page.getByText("Aucun message.")).toBeVisible();
  const dialogue = page.getByRole("dialog");

  async function ecrire(titre: string, choisir: () => Promise<unknown>) {
    await page.getByRole("button", { name: "Écrire un message" }).click();
    await choisir();
    await dialogue.getByLabel("Titre").fill(titre);
    await dialogue.getByLabel("Message").fill(`${PIEGE}\nSeconde ligne`);
    await dialogue.getByRole("button", { name: "Envoyer" }).click();
    await expect(dialogue).toHaveCount(0);
  }

  await ecrire("Pour le chef", async () => {
    await dialogue.getByLabel("Destinataires").selectOption("membre");
    await expect(dialogue.getByLabel("Personne").getByRole("option", { name: "t.directrice" })).toHaveCount(0);
    await dialogue.getByLabel("Personne").selectOption("t.chef");
  });
  await ecrire("Pour les enquêteurs", async () => {
    await dialogue.getByLabel("Destinataires").selectOption("niveau");
    await expect(dialogue.getByLabel("Niveau").getByRole("option", { name: "Directeur" })).toHaveCount(0);
    await dialogue.getByLabel("Niveau").selectOption("Enquêteur");
  });
  await ecrire("Pour tous", async () => {});

  const liste = page.getByRole("list", { name: "Messages" });
  await expect(liste.getByRole("listitem")).toHaveCount(3);
  await expect(liste.getByRole("listitem").first()).toContainText("Envoyé à toute mon équipe");
  await expect(liste.getByRole("listitem").nth(1)).toContainText("Envoyé à tout le niveau « Enquêteur »");
  await expect(liste.getByText(PIEGE).first()).toBeVisible();
  await expect(liste.locator("img, a")).toHaveCount(0);

  // Le destinataire lit, sans le droit d'écrire ni de répondre.
  await page.context().clearCookies();
  await seConnecter(page, "t.chef");
  await page.goto(`/enquetes/${enqueteId}/messages`);
  await expect(liste.getByRole("listitem")).toHaveCount(2);
  await expect(liste.getByRole("listitem").first()).toContainText("Reçu de t.superviseur");
  await expect(page.getByRole("main").getByRole("button")).toHaveCount(0);
});

test("enquête terminée : lecture seule", async ({ page, request }) => {
  const { enqueteId } = await fichesDe(request, "c.directrice");
  await seConnecter(page, "c.directrice");
  await page.goto(`/enquetes/${enqueteId}/messages`);
  await expect(page.getByText("Aucun message.")).toBeVisible();
  await expect(page.getByRole("button", { name: "Écrire un message" })).toHaveCount(0);
});

for (const { nom, viewport } of TAILLES) {
  test.describe(nom, () => {
    test.use({ viewport });

    test("les messages tiennent dans l'écran, au clavier aussi", async ({ page, request }) => {
      const { enqueteId } = await fichesDe(request, "t.directrice");
      await seConnecter(page, "t.directrice");
      await page.goto(`/enquetes/${enqueteId}/messages`);
      await page.getByRole("button", { name: "Écrire un message" }).press("Enter");
      await expect(page.getByRole("dialog").getByLabel("Destinataires")).toBeFocused();
      await page.keyboard.press("Escape");
      await expect(page.getByRole("dialog")).toHaveCount(0);
      await sansDefilementHorizontal(page);
    });
  });
}
