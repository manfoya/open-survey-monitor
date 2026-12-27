"use server";

import { api } from "@/lib/api";
import { tenter, texte } from "@/lib/tenter";

export async function envoyerMessage(enqueteId: number, donnees: FormData) {
  const cible = texte(donnees, "cible");
  return tenter(enqueteId, async (base) => {
    await api(`${base}/messages`, {
      method: "POST",
      corps: {
        cible,
        niveau_id: cible === "niveau" ? Number(texte(donnees, "niveau_id")) : null,
        membre_id: cible === "membre" ? Number(texte(donnees, "membre_id")) : null,
        titre: texte(donnees, "titre"),
        contenu: texte(donnees, "contenu"),
      },
    });
  });
}
