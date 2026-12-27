import { expect, test as base } from "@playwright/test";

export { expect };

/**
 * Tout test échoue sur une erreur dans la console du navigateur, ou une erreur non
 * rattrapée. Un test qui en provoque une le dit avec « erreursAttendues ».
 */
export const test = base.extend<{ erreursAttendues: RegExp | null; surveillance: void }>({
  erreursAttendues: [null, { option: true }],
  surveillance: [
    async ({ context, erreursAttendues }, utiliser) => {
      const erreurs: string[] = [];
      context.on("console", (message) => {
        if (message.type() !== "error") return;
        erreurs.push(`${message.text()} ${message.location().url}`);
      });
      context.on("weberror", (erreur) => erreurs.push(erreur.error().message));
      await utiliser();
      expect(erreurs.filter((e) => !erreursAttendues?.test(e))).toEqual([]);
    },
    { auto: true },
  ],
});
