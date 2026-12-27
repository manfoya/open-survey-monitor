import "server-only";

import { api, ErreurApi } from "./api";
import type { FicheComplete } from "./types";

/** La fiche, ou rien si elle n'existe pas ou si la personne ne peut pas la voir. */
export async function lireFiche(enqueteId: string, ficheId: string): Promise<FicheComplete | null> {
  if (!/^\d{1,9}$/.test(ficheId)) return null;
  try {
    return await api<FicheComplete>(`/enquetes/${enqueteId}/soumissions/${ficheId}`);
  } catch (erreur) {
    if (erreur instanceof ErreurApi && erreur.status === 404) return null;
    throw erreur;
  }
}
