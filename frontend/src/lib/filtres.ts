/**
 * Les filtres des fiches, gardés dans l'adresse de la page : les mêmes pour la liste,
 * l'export et la carte.
 */
import { estUnJour, NOMS_ETATS } from "./format";
import type { EtatFiche } from "./types";

export type Filtres = {
  etat?: EtatFiche;
  /** Identifiant d'un membre, ou « sans » pour les fiches sans agent. */
  agent?: string;
  equipe?: boolean;
  du?: string;
  au?: string;
};

export type Adresse = Record<string, string | string[] | undefined>;

export function lireFiltres(adresse: Adresse): Filtres {
  const { etat, agent, equipe, du, au } = adresse;
  return {
    etat: typeof etat === "string" && etat in NOMS_ETATS ? (etat as EtatFiche) : undefined,
    agent: typeof agent === "string" && /^(sans|\d{1,9})$/.test(agent) ? agent : undefined,
    equipe: equipe === "1" || undefined,
    du: estUnJour(du) ? du : undefined,
    au: estUnJour(au) ? au : undefined,
  };
}

/** Les filtres tels que les écrit l'adresse de la page. */
export function ecrireFiltres(filtres: Filtres, autres: Record<string, string> = {}): string {
  const champs = new URLSearchParams();
  for (const [nom, valeur] of Object.entries(filtres)) {
    if (valeur) champs.set(nom, valeur === true ? "1" : valeur);
  }
  for (const [nom, valeur] of Object.entries(autres)) champs.set(nom, valeur);
  return champs.size ? `?${champs}` : "";
}

/** Les mêmes, tels que l'API les attend. */
export function parametresApi({ etat, agent, equipe, du, au }: Filtres): URLSearchParams {
  const champs = new URLSearchParams();
  if (etat) champs.set("etat", etat);
  if (agent === "sans") champs.set("sans_membre", "true");
  else if (agent) {
    champs.set("membre_id", agent);
    if (equipe) champs.set("avec_equipe", "true");
  }
  if (du) champs.set("du", du);
  if (au) champs.set("au", au);
  return champs;
}
