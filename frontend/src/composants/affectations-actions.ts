"use server";

import { api } from "@/lib/api";
import { entier, tenter, texte } from "@/lib/tenter";

const periode = (donnees: FormData) => ({
  date_debut: texte(donnees, "date_debut") || null,
  date_fin: texte(donnees, "date_fin") || null,
});

export async function affecter(enqueteId: number, donnees: FormData) {
  return tenter(enqueteId, async (base) => {
    await api(`${base}/affectations`, {
      method: "POST",
      corps: {
        zone_id: Number(texte(donnees, "zone_id")),
        membre_id: Number(texte(donnees, "membre_id")),
        ...periode(donnees),
      },
    });
  });
}

export async function changerDates(enqueteId: number, affectationId: number, donnees: FormData) {
  return tenter(enqueteId, async (base) => {
    await api(`${base}/affectations/${entier(affectationId)}`, {
      method: "PATCH",
      corps: periode(donnees),
    });
  });
}

export async function activerAffectation(enqueteId: number, affectationId: number, active: boolean) {
  return tenter(enqueteId, async (base) => {
    await api(`${base}/affectations/${entier(affectationId)}`, {
      method: "PATCH",
      corps: { est_active: active },
    });
  });
}
