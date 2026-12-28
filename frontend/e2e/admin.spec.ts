
import { expect, test } from "./base";
import { saisir, sansDefilementHorizontal, seConnecter, TAILLES } from "./outils";

const NOUVEAU = "Autre-mot-de-passe-2";

test("préparer une enquête de bout en bout", async ({ page }) => {
  await seConnecter(page, "admin.fictif");
  await expect(page).toHaveURL(/\/admin\/enquetes$/);
  const dialogue = page.getByRole("dialog");
  const detail = page.getByRole("region", { name: "Détail de l'enquête" });

  await test.step("créer des comptes", async () => {
    await page.getByRole("link", { name: "Comptes" }).click();
    for (const nom of ["nouveau.chef", "autre.responsable"]) {
      await page.getByRole("button", { name: "Créer un compte" }).click();
      await dialogue.getByLabel("Identifiant du compte").fill(nom);
      await dialogue.getByLabel("Mot de passe").fill(NOUVEAU);
      await dialogue.getByRole("button", { name: "Créer" }).click();
      await expect(dialogue).toHaveCount(0);
      await expect(page.getByRole("link", { name: new RegExp(nom) })).toBeVisible();
    }
  });

  await test.step("créer l'enquête", async () => {
    await page.getByRole("link", { name: "Enquêtes" }).click();
    await page.getByRole("button", { name: "Créer une enquête" }).click();
    await dialogue.getByLabel("Nom de l'enquête").fill("Enquête Neuve");
    await dialogue.getByRole("button", { name: "Créer" }).click();
    await expect(detail.getByRole("heading", { name: "Enquête Neuve" })).toBeVisible();
  });

  await test.step("ajouter un niveau et cocher des droits", async () => {
    await detail.getByRole("button", { name: "Ajouter un niveau" }).click();
    await dialogue.getByLabel("Nom du niveau").fill("Agent");
    await dialogue.getByRole("button", { name: "Ajouter" }).click();
    await detail.getByRole("button", { name: "Agent", exact: true }).click();
    const collecter = detail.getByRole("checkbox", { name: "Collecter des fiches" });
    await expect(collecter).not.toBeChecked();
    await collecter.click();
    await expect(collecter).toBeChecked();
    await expect(detail.getByRole("checkbox", { name: /Exporter les fiches/ })).toBeDisabled();
    await page.reload();
    await detail.getByRole("button", { name: "Agent", exact: true }).click();
    await expect(collecter).toBeChecked();
  });

  await test.step("nommer puis remplacer le responsable, avec confirmation", async () => {
    await detail.getByRole("button", { name: "Nommer un responsable" }).click();
    await dialogue.getByLabel("Compte").selectOption("nouveau.chef");
    await dialogue.getByRole("button", { name: "Nommer" }).click();
    await expect(dialogue).toHaveCount(0);

    await detail.getByRole("button", { name: "Nommer quelqu'un d'autre" }).click();
    await dialogue.getByLabel("Compte").selectOption("autre.responsable");
    // Sans la confirmation, rien ne part.
    await dialogue.getByRole("button", { name: "Remplacer le responsable" }).click();
    await expect(dialogue).toBeVisible();
    await dialogue.getByRole("checkbox").check();
    await dialogue.getByRole("button", { name: "Remplacer le responsable" }).click();
    await expect(dialogue).toHaveCount(0);
    await expect(page.getByRole("link", { name: /Enquête Neuve/ })).toContainText(
      "autre.responsable",
    );
  });

  await test.step("régler la source sans jamais revoir le secret", async () => {
    await detail.getByRole("button", { name: "Régler la source" }).click();
    await expect(dialogue).toContainText("Demandez ces informations à la personne qui gère CSWeb.");
    for (const aide of ["L'adresse utilisée par les tablettes", "MENAGES_DICT", "en lecture seule"]) {
      await expect(dialogue).toContainText(aide);
    }
    await dialogue.getByLabel("Adresse du serveur CSWeb").fill("https://csweb.exemple.invalid");
    await dialogue.getByLabel("Dictionnaire").fill("FICTIF_DICT");
    await dialogue.getByLabel("Identifiant CSWeb").fill("lecteur.fictif");
    await dialogue.getByLabel("Mot de passe CSWeb").fill("secret-fictif-tres-reconnaissable");
    await dialogue.getByRole("button", { name: "Enregistrer" }).click();
    await expect(detail.getByText("Mot de passe : enregistré")).toBeVisible();

    await page.reload();
    await detail.getByRole("button", { name: "Régler la source" }).click();
    await expect(dialogue.getByLabel("Mot de passe CSWeb")).toHaveValue("");
    await expect(dialogue.getByLabel("Identifiant CSWeb")).toHaveValue("");
    expect(await page.content()).not.toContain("secret-fictif-tres-reconnaissable");
    await dialogue.getByRole("button", { name: "Annuler" }).click();

    await detail.getByRole("button", { name: "Tester la connexion" }).click();
    await expect(detail.getByRole("alert")).toBeVisible();
  });

  await test.step("renommer l'enquête", async () => {
    await detail.getByRole("button", { name: "Renommer", exact: true }).click();
    await dialogue.getByLabel("Nouveau nom de l'enquête").fill("Enquête Renommée");
    await dialogue.getByRole("button", { name: "Enregistrer le nom" }).click();
    await expect(detail.getByRole("heading", { name: "Enquête Renommée" })).toBeVisible();
    await detail.getByRole("button", { name: "Renommer", exact: true }).click();
    await dialogue.getByLabel("Nouveau nom de l'enquête").fill("Enquête Neuve");
    await dialogue.getByRole("button", { name: "Enregistrer le nom" }).click();
    await expect(detail.getByRole("heading", { name: "Enquête Neuve" })).toBeVisible();
  });

  await test.step("activer puis terminer", async () => {
    await detail.getByRole("button", { name: "Activer l'enquête" }).click();
    await dialogue.getByRole("button", { name: "Activer" }).click();
    await expect(page.getByRole("link", { name: /Enquête Neuve/ })).toContainText("Active");

    await detail.getByRole("button", { name: "Terminer l'enquête" }).click();
    await dialogue.getByRole("button", { name: "Annuler" }).click();
    await expect(page.getByRole("link", { name: /Enquête Neuve/ })).toContainText("Active");
    await detail.getByRole("button", { name: "Terminer l'enquête" }).click();
    await dialogue.getByRole("button", { name: "Oui, terminer" }).click();
    await expect(page.getByRole("link", { name: /Enquête Neuve/ })).toContainText("Terminée");
    await expect(detail.getByRole("button", { name: "Régler la source" })).toHaveCount(0);
    await expect(detail.getByRole("button", { name: "Renommer", exact: true })).toHaveCount(0);
    await expect(detail.getByRole("checkbox", { name: "Collecter des fiches" })).toBeDisabled();
  });

  await test.step("la supprimer en retapant son nom", async () => {
    await detail.getByRole("button", { name: "Supprimer définitivement" }).click();
    // Le responsable remplacé compte aussi : sa ligne disparaît.
    await expect(dialogue).toContainText("0 fiche et 2 membres");
    await expect(dialogue).toContainText("C'est définitif");
    const nom = dialogue.getByLabel("Retapez le nom de l'enquête");
    await nom.fill("Enquête neuve");
    await dialogue.getByRole("button", { name: "Supprimer définitivement" }).click();
    await expect(dialogue.getByRole("alert")).toContainText("n'est pas celui de l'enquête");
    await nom.fill("Enquête Neuve");
    await dialogue.getByRole("button", { name: "Supprimer définitivement" }).click();
    await expect(dialogue).toHaveCount(0);
    await expect(page.getByRole("link", { name: /Enquête Neuve/ })).toHaveCount(0);
    await page.getByRole("link", { name: "Historique" }).click();
    await expect(page.getByText("Enquête supprimée")).toBeVisible();
  });
});

test("nouveau mot de passe, désactivation et réactivation d'un compte", async ({ page }) => {
  await seConnecter(page, "admin.fictif");
  const dialogue = page.getByRole("dialog");
  const detail = page.getByRole("region", { name: "Détail du compte" });
  await page.getByRole("link", { name: "Comptes" }).click();
  await page.getByRole("link", { name: /a\.modifier/ }).click();
  await expect(detail.getByRole("heading", { name: "a.modifier" })).toBeVisible();

  await detail.getByRole("button", { name: "Désactiver" }).click();
  await dialogue.getByRole("button", { name: "Oui, désactiver" }).click();
  await expect(page.getByRole("link", { name: /a\.modifier/ })).toContainText("Désactivé");
  await detail.getByRole("button", { name: "Réactiver" }).click();
  await dialogue.getByRole("button", { name: "Réactiver" }).click();
  await expect(page.getByRole("link", { name: /a\.modifier/ })).toContainText("Actif");

  await detail.getByRole("button", { name: "Nouveau mot de passe" }).click();
  await dialogue.getByLabel("Nouveau mot de passe").fill(NOUVEAU);
  await dialogue.getByRole("button", { name: "Enregistrer" }).click();
  await expect(dialogue).toHaveCount(0);

  await page.getByRole("button", { name: "Se déconnecter" }).click();
  await saisir(page, "a.modifier", NOUVEAU);
  await expect(page).toHaveURL(/\/sans-enquete$/);
});

test("un compte ordinaire n'entre pas dans le portail", async ({ page }) => {
  await seConnecter(page, "principale");

  for (const chemin of ["/admin/enquetes", "/admin/comptes"]) {
    await page.goto(chemin);
    await expect(page.getByRole("heading", { name: "Accès refusé" })).toBeVisible();
    await expect(page.getByText("sans.enquete")).toHaveCount(0);
  }
});

for (const { nom, viewport } of TAILLES) {
  test.describe(nom, () => {
    test.use({ viewport });

    test("le portail tient dans l'écran", async ({ page }) => {
      await seConnecter(page, "admin.fictif");
      await expect(page.getByRole("heading", { name: "Niveaux et droits" })).toBeVisible();
      await sansDefilementHorizontal(page);
      await page.getByRole("link", { name: "Comptes" }).click();
      await expect(page.getByRole("button", { name: "Créer un compte" })).toBeVisible();
      await sansDefilementHorizontal(page);
    });
  });
}

test("créer un compte et le placer dans une enquête", async ({ page }) => {
  await seConnecter(page, "admin.fictif");
  const dialogue = page.getByRole("dialog");
  const detail = page.getByRole("region", { name: "Détail du compte" });
  await page.goto("/admin");
  await expect(page).toHaveURL(/\/admin\/enquetes$/);
  await page.getByRole("link", { name: "Comptes" }).click();

  await page.getByRole("button", { name: "Créer un compte" }).click();
  await dialogue.getByLabel("Identifiant du compte").fill("ajoute.direct");
  await dialogue.getByLabel("Mot de passe").fill(NOUVEAU);
  const enquetes = dialogue.getByLabel(/Ajouter à une enquête/);
  await expect(enquetes.getByRole("option", { name: "Enquête Neuve" })).toHaveCount(0);

  // Sans responsable principal : on le dit, et rien ne part.
  await enquetes.selectOption("Enquête Gamma");
  await expect(dialogue.getByText("Nommez d'abord le responsable principal")).toBeVisible();
  await dialogue.getByRole("button", { name: "Créer" }).click();
  await expect(dialogue).toBeVisible();

  await enquetes.selectOption("Enquête Alpha");
  await expect(dialogue.getByLabel("Niveau", { exact: true }).getByRole("option", { name: "Directeur" })).toHaveCount(
    0,
  );
  await dialogue.getByLabel("Niveau", { exact: true }).selectOption("Enquêteur");
  await dialogue.getByLabel("Chef", { exact: true }).selectOption({ label: "chef, Chef d'équipe" });
  await dialogue.getByLabel("Code agent").fill("A-77");
  await dialogue.getByRole("button", { name: "Créer" }).click();
  await expect(dialogue).toHaveCount(0);
  await expect(detail.getByRole("heading", { name: "ajoute.direct" })).toBeVisible();
  await expect(detail).toContainText("Enquête Alpha");

  // Un code déjà donné : ni compte ni ajout.
  await page.getByRole("button", { name: "Créer un compte" }).click();
  await dialogue.getByLabel("Identifiant du compte").fill("code.pris");
  await dialogue.getByLabel("Mot de passe").fill(NOUVEAU);
  await dialogue.getByLabel(/Ajouter à une enquête/).selectOption("Enquête Alpha");
  await dialogue.getByLabel("Niveau", { exact: true }).selectOption("Enquêteur");
  await dialogue.getByLabel("Chef", { exact: true }).selectOption({ label: "chef, Chef d'équipe" });
  await dialogue.getByLabel("Code agent").fill("A-77");
  await dialogue.getByRole("button", { name: "Créer" }).click();
  await expect(dialogue.getByRole("alert")).toContainText("ne peut pas être donné");
  await dialogue.getByRole("button", { name: "Annuler" }).click();
  await expect(page.getByRole("link", { name: /code\.pris/ })).toHaveCount(0);
});

test("un compte sans enquête : quoi faire ensuite, puis l'ajout", async ({ page }) => {
  await seConnecter(page, "admin.fictif");
  const dialogue = page.getByRole("dialog");
  const detail = page.getByRole("region", { name: "Détail du compte" });
  await page.goto("/admin/comptes");

  await page.getByRole("button", { name: "Créer un compte" }).click();
  await dialogue.getByLabel("Identifiant du compte").fill("plus.tard");
  await dialogue.getByLabel("Mot de passe").fill(NOUVEAU);
  await dialogue.getByRole("button", { name: "Créer" }).click();
  await expect(detail.getByRole("status")).toContainText("aucune enquête");

  await detail.getByRole("button", { name: "Ajouter à une enquête" }).click();
  await dialogue.getByLabel("Enquête", { exact: true }).selectOption("Enquête Alpha");
  await dialogue.getByLabel("Niveau", { exact: true }).selectOption("Chef d'équipe");
  await dialogue.getByLabel("Chef", { exact: true }).selectOption({ label: "principale, Directeur" });
  await dialogue.getByRole("button", { name: "Ajouter" }).click();
  await expect(dialogue).toHaveCount(0);
  await expect(detail).toContainText("Enquête Alpha");
  await expect(detail.getByRole("status")).toHaveCount(0);
});

test("comptes : règle, confirmation d'un administrateur, suppression et historique", async ({ page }) => {
  await seConnecter(page, "Admin.Fictif");
  await page.getByRole("link", { name: "Comptes" }).click();
  const dialogue = page.getByRole("dialog");
  const detail = page.getByRole("region", { name: "Détail du compte" });

  await page.getByRole("link", { name: /admin\.fictif/ }).click();
  await expect(detail).toContainText("C'est votre compte");
  await expect(detail.getByRole("button", { name: "Désactiver" })).toHaveCount(0);

  await page.getByRole("button", { name: "Créer un compte" }).click();
  await expect(dialogue).toContainText("en commençant par une lettre");
  await dialogue.getByLabel("Identifiant du compte").fill("Admin.Temporaire");
  await dialogue.getByLabel("Mot de passe").fill(NOUVEAU);
  await dialogue.getByLabel("Compte administrateur").check();
  // Sans la confirmation, rien ne part.
  await dialogue.getByRole("button", { name: "Créer" }).click();
  await expect(dialogue).toBeVisible();
  await dialogue.getByLabel(/Je confirme/).check();
  await dialogue.getByRole("button", { name: "Créer" }).click();
  await expect(dialogue).toHaveCount(0);

  await expect(detail.getByRole("heading", { name: "admin.temporaire" })).toBeVisible();
  await detail.getByRole("button", { name: "Supprimer" }).click();
  await dialogue.getByRole("button", { name: "Oui, supprimer" }).click();
  await expect(page.getByRole("link", { name: /admin\.temporaire/ })).toHaveCount(0);

  await page.getByRole("link", { name: "Historique" }).click();
  const historique = page.getByRole("list", { name: "Actions des administrateurs" });
  await expect(historique).toContainText("Compte supprimé · compte admin.temporaire");
  await expect(historique).toContainText("Compte administrateur créé");
  await sansDefilementHorizontal(page);
});
