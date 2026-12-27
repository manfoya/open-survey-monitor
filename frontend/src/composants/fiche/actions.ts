"use server";

/** L'API revérifie tout à chaque décision : droits, hiérarchie, version vue et motif. */
import { revalidatePath } from "next/cache";

import { api, ErreurApi } from "@/lib/api";

export type Issue = { etat: "enregistree" | "conflit" | "refusee" | "perdue"; message?: string };

export async function decider(
  enqueteId: number,
  ficheId: number,
  decision: "validee" | "rejetee",
  version: string,
  motif: string,
): Promise<Issue> {
  if (!Number.isSafeInteger(enqueteId) || !Number.isSafeInteger(ficheId)) {
    throw new Error("Identifiant invalide.");
  }
  try {
    await api(`/enquetes/${enqueteId}/soumissions/${ficheId}/decisions`, {
      method: "POST",
      corps: { decision, version, motif: motif || null },
    });
  } catch (erreur) {
    if (!(erreur instanceof ErreurApi)) throw erreur;
    // Sans revalidation : la page doit d'abord être fixée sur cette fiche.
    if (erreur.status === 409) return { etat: "conflit", message: erreur.message };
    if (erreur.status >= 500) return { etat: "perdue" };
    return { etat: "refusee", message: erreur.message };
  }
  revalidatePath(`/enquetes/${enqueteId}`, "layout");
  return { etat: "enregistree" };
}
