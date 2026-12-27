"use server";

import { api } from "@/lib/api";
import { entier, tenter, texte } from "@/lib/tenter";
import type { Droit, TypeRegle } from "@/lib/types";

/* Contrôles */

const REGLES: TypeRegle[] = [
  "duree_minimale",
  "heures_travail",
  "jours_interdits",
  "gps",
  "max_par_jour",
  "doublon",
];

/** Les paramètres saisis, ou null : ceux enregistrés sont alors gardés. */
function parametres(type: TypeRegle, donnees: FormData) {
  const nombre = (nom: string) => Number(texte(donnees, nom));
  switch (type) {
    case "duree_minimale":
      return texte(donnees, "minutes") ? { minutes: nombre("minutes") } : null;
    case "max_par_jour":
      return texte(donnees, "maximum") ? { maximum: nombre("maximum") } : null;
    case "heures_travail":
      return texte(donnees, "debut") || texte(donnees, "fin")
        ? { debut: texte(donnees, "debut"), fin: texte(donnees, "fin") }
        : null;
    case "jours_interdits": {
      const jours_semaine = donnees.getAll("jours_semaine").map(Number);
      const dates = donnees.getAll("dates").map(String);
      return jours_semaine.length || dates.length ? { jours_semaine, dates } : null;
    }
    case "doublon":
      return { variables_ignorees: donnees.getAll("ignorees").map(String) };
    case "gps":
      return null;
  }
}

export async function reglerRegle(enqueteId: number, type: TypeRegle, donnees: FormData) {
  if (!REGLES.includes(type)) throw new Error("Règle inconnue.");
  return tenter(enqueteId, async (base) => {
    await api(`${base}/regles/${type}`, {
      method: "PUT",
      corps: { active: donnees.get("active") === "on", parametres: parametres(type, donnees) },
    });
  });
}

/* Variables */

export type Import = { importees: number; nouvelles: string[]; absentes: string[] };

export async function importerVariables(enqueteId: number) {
  let resume: Import | null = null;
  const resultat = await tenter(enqueteId, async (base) => {
    resume = await api<Import>(`${base}/variables/importer`, { method: "POST" });
  });
  return { ...resultat, resume: resume as Import | null };
}

export async function reglerVariable(enqueteId: number, variableId: number, donnees: FormData) {
  const corps: Record<string, unknown> = {
    libelle: texte(donnees, "libelle"),
    fonction: texte(donnees, "fonction") || null,
  };
  // Le champ n'est là que pour les dates et les heures.
  if (donnees.has("format_date")) corps.format_date = texte(donnees, "format_date") || null;
  if (donnees.has("statuts")) {
    const statuts: Record<string, string[]> = { complet: [], partiel: [], refus: [] };
    const valeurs = donnees.getAll("valeur").map(String);
    donnees.getAll("statut").forEach((statut, i) => {
      const liste = statuts[String(statut)];
      const valeur = valeurs[i].trim();
      if (liste && valeur && !liste.includes(valeur)) liste.push(valeur);
    });
    corps.valeurs_statut = statuts;
  }
  return tenter(enqueteId, async (base) => {
    await api(`${base}/variables/${entier(variableId)}`, { method: "PATCH", corps });
  });
}

export async function choisirImportantes(enqueteId: number, donnees: FormData) {
  return tenter(enqueteId, async (base) => {
    await api(`${base}/variables-importantes`, {
      method: "PUT",
      corps: { variables: donnees.getAll("variable").map(Number) },
    });
  });
}

/* Zones */

const zone = (donnees: FormData) => ({
  nom: texte(donnees, "nom"),
  latitude: Number(texte(donnees, "latitude").replace(",", ".")),
  longitude: Number(texte(donnees, "longitude").replace(",", ".")),
  rayon_metres: Number(texte(donnees, "rayon_metres")),
});

export async function creerZone(enqueteId: number, donnees: FormData) {
  return tenter(enqueteId, async (base) => {
    const cree = await api<{ id: number }>(`${base}/zones`, { method: "POST", corps: zone(donnees) });
    return `/enquetes/${enqueteId}/reglages?partie=zones&zone=${cree.id}`;
  });
}

export async function modifierZone(enqueteId: number, zoneId: number, donnees: FormData) {
  return tenter(enqueteId, async (base) => {
    await api(`${base}/zones/${entier(zoneId)}`, { method: "PATCH", corps: zone(donnees) });
  });
}

export async function supprimerZone(enqueteId: number, zoneId: number) {
  return tenter(enqueteId, async (base) => {
    await api(`${base}/zones/${entier(zoneId)}`, { method: "DELETE" });
    return `/enquetes/${enqueteId}/reglages?partie=zones`;
  });
}

/* Niveaux */

export async function ajouterNiveau(enqueteId: number, donnees: FormData) {
  return tenter(enqueteId, async (base) => {
    await api(`${base}/niveaux`, { method: "POST", corps: { nom: texte(donnees, "nom") } });
  });
}

export async function renommerNiveau(enqueteId: number, niveauId: number, donnees: FormData) {
  return tenter(enqueteId, async (base) => {
    await api(`${base}/niveaux/${entier(niveauId)}`, {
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
  return tenter(enqueteId, async (base) => {
    await api(`${base}/niveaux/${entier(niveauId)}`, { method: "PATCH", corps: changements });
  });
}

export async function supprimerNiveau(enqueteId: number, niveauId: number) {
  return tenter(enqueteId, async (base) => {
    await api(`${base}/niveaux/${entier(niveauId)}`, { method: "DELETE" });
  });
}

/* Synchro */

export async function lancerSynchro(enqueteId: number, suppressions: number | null) {
  return tenter(enqueteId, async (base) => {
    await api(`${base}/synchros`, {
      method: "POST",
      corps: { suppressions_acceptees: suppressions === null ? null : entier(suppressions) },
    });
  });
}

export async function planifierSynchro(enqueteId: number, donnees: FormData) {
  const minutes = texte(donnees, "intervalle");
  return tenter(enqueteId, async (base) => {
    await api(`${base}/planification`, {
      method: "PUT",
      corps: { intervalle_minutes: minutes ? Number(minutes) : null },
    });
  });
}
