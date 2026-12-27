import "server-only";

import { cache } from "react";

import { api, ErreurApi } from "./api";
import type { Compte, Enquete, Moi } from "./types";

/**
 * La personne dans une enquête, lue une fois par requête. Null si l'enquête n'existe
 * pas ou si la personne n'en est pas membre.
 */
export const contexte = cache(async (enqueteId: string) => {
  if (!/^\d{1,9}$/.test(enqueteId)) return null;
  try {
    const [compte, enquetes, moi] = await Promise.all([
      api<Compte>("/auth/moi"),
      api<Enquete[]>("/enquetes/"),
      api<Moi>(`/enquetes/${enqueteId}/moi`),
    ]);
    const enquete = enquetes.find((e) => e.id === Number(enqueteId));
    return enquete ? { compte, enquetes, enquete, moi } : null;
  } catch (erreur) {
    // 403 : un compte admin, qui n'est membre d'aucune enquête.
    if (erreur instanceof ErreurApi && (erreur.status === 404 || erreur.status === 403)) {
      return null;
    }
    throw erreur;
  }
});
