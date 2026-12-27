"use server";

import { api } from "@/lib/api";
import { entier, tenter, texte } from "@/lib/tenter";

export async function creerQuota(enqueteId: number, donnees: FormData) {
  let definition: unknown;
  try {
    definition = JSON.parse(texte(donnees, "definition"));
  } catch {
    return { erreur: "La condition est illisible." };
  }
  return tenter(enqueteId, async (base) => {
    await api(`${base}/quotas`, {
      method: "POST",
      corps: { description: texte(donnees, "description"), definition },
    });
  });
}

export async function activerQuota(enqueteId: number, quotaId: number, actif: boolean) {
  return tenter(enqueteId, async (base) => {
    await api(`${base}/quotas/${entier(quotaId)}`, {
      method: "PATCH",
      corps: { est_actif: actif },
    });
  });
}

export async function fixerObjectif(enqueteId: number, quotaId: number, donnees: FormData) {
  return tenter(enqueteId, async (base) => {
    const membreId = entier(Number(texte(donnees, "membre_id")));
    await api(`${base}/quotas/${entier(quotaId)}/objectifs/${membreId}`, {
      method: "PUT",
      corps: { cible: Number(texte(donnees, "cible")) },
    });
  });
}

export async function supprimerObjectif(enqueteId: number, quotaId: number, membreId: number) {
  return tenter(enqueteId, async (base) => {
    await api(`${base}/quotas/${entier(quotaId)}/objectifs/${entier(membreId)}`, {
      method: "DELETE",
    });
  });
}
