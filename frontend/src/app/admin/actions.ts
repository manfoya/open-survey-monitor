"use server";

/**
 * Les actions du portail admin. L'API vérifie à chaque appel que le compte est admin :
 * rien ici n'autorise quoi que ce soit.
 */
import { revalidatePath } from "next/cache";

import type { Resultat } from "@/composants/action-en-dialogue";
import { api, ErreurApi } from "@/lib/api";
import type { Droit, StatutEnquete } from "@/lib/types";

/** Les arguments viennent du navigateur : un identifiant doit rester un nombre. */
function entier(valeur: number): number {
  if (!Number.isSafeInteger(valeur)) throw new Error("Identifiant invalide.");
  return valeur;
}

const texte = (donnees: FormData, nom: string) => String(donnees.get(nom) ?? "").trim();

async function tenter(appel: () => Promise<string | void>): Promise<Resultat> {
  let vers: string | void;
  try {
    vers = await appel();
  } catch (erreur) {
    // Une redirection (session finie) doit continuer son chemin.
    if (erreur instanceof ErreurApi) return { erreur: erreur.message };
    throw erreur;
  }
  revalidatePath("/admin", "layout");
  return vers ? { vers } : {};
}

export async function creerEnquete(donnees: FormData) {
  return tenter(async () => {
    const enquete = await api<{ id: number }>("/admin/enquetes", {
      method: "POST",
      corps: {
        nom: texte(donnees, "nom"),
        type_source: texte(donnees, "type_source"),
        fuseau_horaire: texte(donnees, "fuseau_horaire"),
      },
    });
    return `/admin/enquetes?enquete=${enquete.id}#detail`;
  });
}

export async function changerStatut(enqueteId: number, statut: StatutEnquete) {
  return tenter(async () => {
    await api(`/admin/enquetes/${entier(enqueteId)}`, { method: "PATCH", corps: { statut } });
  });
}

export async function supprimerEnquete(enqueteId: number, donnees: FormData) {
  return tenter(async () => {
    // Le nom part tel quel : le serveur veut le nom exact.
    await api(`/admin/enquetes/${entier(enqueteId)}/suppression`, {
      method: "POST",
      corps: { nom: String(donnees.get("nom") ?? "") },
    });
    return "/admin/enquetes";
  });
}

export async function renommerEnquete(enqueteId: number, donnees: FormData) {
  return tenter(async () => {
    await api(`/admin/enquetes/${entier(enqueteId)}`, {
      method: "PATCH",
      corps: { nom: texte(donnees, "nom") },
    });
  });
}

export async function reglerSource(enqueteId: number, donnees: FormData): Promise<Resultat> {
  const username = texte(donnees, "username");
  // Un mot de passe peut commencer ou finir par une espace.
  const password = String(donnees.get("password") ?? "");
  if (Boolean(username) !== Boolean(password)) {
    return { erreur: "Saisissez l'identifiant et le mot de passe, ou laissez les deux vides." };
  }
  return tenter(async () => {
    await api(`/admin/enquetes/${entier(enqueteId)}/source`, {
      method: "PUT",
      corps: {
        config: {
          adresse: texte(donnees, "adresse"),
          dictionnaire: texte(donnees, "dictionnaire"),
        },
        // Absent : le secret enregistré est conservé.
        ...(username ? { secret: { username, password } } : {}),
      },
    });
  });
}

export async function testerSource(enqueteId: number): Promise<{ ok: boolean; message: string }> {
  try {
    const resultat = await api<{ ok: boolean; message: string | null }>(
      `/admin/enquetes/${entier(enqueteId)}/source/tester`,
      { method: "POST" },
    );
    return {
      ok: resultat.ok,
      message: resultat.ok ? "La source répond." : (resultat.message ?? "La source ne répond pas."),
    };
  } catch (erreur) {
    if (erreur instanceof ErreurApi) return { ok: false, message: erreur.message };
    throw erreur;
  }
}

export async function nommerResponsable(enqueteId: number, donnees: FormData) {
  return tenter(async () => {
    await api(`/admin/enquetes/${entier(enqueteId)}/responsable`, {
      method: "PUT",
      corps: { username: texte(donnees, "username") },
    });
  });
}

export async function ajouterNiveau(enqueteId: number, donnees: FormData) {
  return tenter(async () => {
    await api(`/admin/enquetes/${entier(enqueteId)}/niveaux`, {
      method: "POST",
      corps: { nom: texte(donnees, "nom") },
    });
  });
}

export async function renommerNiveau(enqueteId: number, niveauId: number, donnees: FormData) {
  return tenter(async () => {
    await api(`/admin/enquetes/${entier(enqueteId)}/niveaux/${entier(niveauId)}`, {
      method: "PATCH",
      corps: { nom: texte(donnees, "nom") },
    });
  });
}

export async function reglerNiveau(
  enqueteId: number,
  niveauId: number,
  changements: { droits?: Droit[]; multi_enquetes?: boolean },
) {
  return tenter(async () => {
    await api(`/admin/enquetes/${entier(enqueteId)}/niveaux/${entier(niveauId)}`, {
      method: "PATCH",
      corps: changements,
    });
  });
}

export async function supprimerNiveau(enqueteId: number, niveauId: number) {
  return tenter(async () => {
    await api(`/admin/enquetes/${entier(enqueteId)}/niveaux/${entier(niveauId)}`, {
      method: "DELETE",
    });
  });
}

/** Les champs d'ajout à une enquête, ou rien si aucune n'est choisie. */
function ajout(donnees: FormData) {
  if (!texte(donnees, "enquete_id")) return undefined;
  return {
    enquete_id: Number(texte(donnees, "enquete_id")),
    niveau_id: Number(texte(donnees, "niveau_id")),
    chef_id: Number(texte(donnees, "chef_id")),
    code_agent: texte(donnees, "code_agent") || null,
  };
}

export async function ajouterAUneEnquete(compteId: number, donnees: FormData) {
  return tenter(async () => {
    await api(`/admin/comptes/${entier(compteId)}/enquetes`, {
      method: "POST",
      corps: ajout(donnees) ?? {},
    });
  });
}

export async function creerCompte(donnees: FormData) {
  return tenter(async () => {
    const compte = await api<{ id: number }>("/admin/comptes", {
      method: "POST",
      corps: {
        username: texte(donnees, "username"),
        password: String(donnees.get("password") ?? ""),
        est_admin: donnees.get("est_admin") === "on",
        ajout: ajout(donnees),
      },
    });
    return `/admin/comptes?compte=${compte.id}#detail`;
  });
}

export async function changerMotDePasse(compteId: number, donnees: FormData) {
  return tenter(async () => {
    await api(`/admin/comptes/${entier(compteId)}`, {
      method: "PATCH",
      corps: { password: String(donnees.get("password") ?? "") },
    });
  });
}

export async function activerCompte(compteId: number, actif: boolean) {
  return tenter(async () => {
    await api(`/admin/comptes/${entier(compteId)}`, {
      method: "PATCH",
      corps: { est_actif: actif },
    });
  });
}

export async function supprimerCompte(compteId: number) {
  return tenter(async () => {
    await api(`/admin/comptes/${entier(compteId)}`, { method: "DELETE" });
    return "/admin/comptes";
  });
}
