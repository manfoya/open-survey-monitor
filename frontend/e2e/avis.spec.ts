import { expect, test } from "./base";
import { fichesDe, seConnecter } from "./outils";

const ECHEC = "La dernière synchro a échoué.";
const AUCUNE = "Aucune synchro pour le moment.";

test("un échec et une synchro jamais demandée sont signalés", async ({ page, request }) => {
  const echouee = await fichesDe(request, "r.directrice");
  const jamais = await fichesDe(request, "q.directrice");
  const planifier = (intervalle_minutes: number | null) =>
    request.put(`${jamais.base}/planification`, {
      headers: jamais.headers,
      data: { intervalle_minutes },
    });
  expect((await planifier(60)).ok()).toBe(true);

  try {
    await seConnecter(page, "admin.fictif");
    const ligne = (nom: string) => page.getByRole("link", { name: new RegExp(nom) });
    await expect(ligne("Enquête Réglages")).toContainText(ECHEC);
    await expect(ligne("Enquête Quotas")).toContainText(AUCUNE);
    await expect(ligne("Enquête Alpha")).not.toContainText("synchro");

    await page.context().clearCookies();
    await seConnecter(page, "q.directrice");
    await expect(page.getByRole("status").filter({ hasText: AUCUNE })).toBeVisible();

    await page.context().clearCookies();
    await seConnecter(page, "r.directrice");
    await page.goto(`/enquetes/${echouee.enqueteId}/suivi`);
    await expect(page.getByRole("alert").filter({ hasText: "synchro en échec" })).toBeVisible();
  } finally {
    // Les autres tests partent d'une enquête sans synchro planifiée.
    await planifier(null);
  }
});
