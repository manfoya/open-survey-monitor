"use server";

import { api } from "@/lib/api";
import { entier, tenter, texte } from "@/lib/tenter";

/** Le code choisi dans la liste, ou saisi ; vide : aucun. */
function code(donnees: FormData) {
  const choix = texte(donnees, "code_choix");
  return (choix === "autre" ? texte(donnees, "code_saisi") : choix) || null;
}

const champs = (donnees: FormData) => ({
  niveau_id: Number(texte(donnees, "niveau_id")),
  chef_id: Number(texte(donnees, "chef_id")),
  code_agent: code(donnees),
  confirmer: donnees.get("confirmer") === "on",
});

export async function ajouterMembre(enqueteId: number, donnees: FormData) {
  return tenter(
    enqueteId,
    async (base) => {
      await api(`${base}/membres`, {
        method: "POST",
        corps: { username: texte(donnees, "username"), ...champs(donnees) },
      });
    },
    true,
  );
}

export async function modifierMembre(enqueteId: number, membreId: number, donnees: FormData) {
  return tenter(
    enqueteId,
    async (base) => {
      await api(`${base}/membres/${entier(membreId)}`, { method: "PATCH", corps: champs(donnees) });
    },
    true,
  );
}

export async function retirerMembre(enqueteId: number, membreId: number) {
  return tenter(enqueteId, async (base) => {
    await api(`${base}/membres/${entier(membreId)}`, { method: "DELETE" });
    return `/enquetes/${enqueteId}/equipe`;
  });
}
