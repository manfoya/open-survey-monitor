import { expect, test } from "./base";

test("/sante répond sans connexion et sans détail", async ({ request }) => {
  const reponse = await request.get("/sante", { maxRedirects: 0 });

  // Les tests du navigateur ne lancent pas de processus de synchro.
  expect(reponse.status()).toBe(503);
  expect(await reponse.text()).toBe("");
});
