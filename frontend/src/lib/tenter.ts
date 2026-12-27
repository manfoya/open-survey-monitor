import "server-only";

import { revalidatePath } from "next/cache";

import type { Resultat } from "@/composants/action-en-dialogue";

import { ErreurApi } from "./api";

/** Les arguments viennent du navigateur : un identifiant doit rester un nombre. */
export function entier(valeur: number): number {
  if (!Number.isSafeInteger(valeur)) throw new Error("Identifiant invalide.");
  return valeur;
}

export const texte = (donnees: FormData, nom: string) => String(donnees.get(nom) ?? "").trim();

/**
 * Une action sur une enquête : le refus du serveur est rendu à la page, qui est relue
 * après un succès. L'API vérifie les droits à chaque appel.
 */
export async function tenter(
  enqueteId: number,
  appel: (base: string) => Promise<string | void>,
  confirmable = false,
): Promise<Resultat> {
  let vers: string | void;
  try {
    vers = await appel(`/enquetes/${entier(enqueteId)}`);
  } catch (erreur) {
    // Une redirection (session finie) doit continuer son chemin.
    if (!(erreur instanceof ErreurApi)) throw erreur;
    const detail = erreur.detail as { soumissions_concernees?: number } | undefined;
    const concernees = detail?.soumissions_concernees;
    return {
      erreur: erreur.message,
      aConfirmer: confirmable && concernees
        ? `Je confirme le changement pour ${concernees} fiche${concernees > 1 ? "s" : ""}.`
        : undefined,
    };
  }
  revalidatePath(`/enquetes/${enqueteId}`, "layout");
  return vers ? { vers } : {};
}
