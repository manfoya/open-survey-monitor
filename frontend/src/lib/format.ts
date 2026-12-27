/**
 * L'écriture des numéros, jours et heures. Les jours sont des textes « AAAA-MM-JJ » ;
 * les heures s'affichent dans le fuseau de l'enquête.
 */
import type { EtatFiche, Fiche } from "./types";

export const numero = (id: number) => String(id).padStart(4, "0");

const JOUR = /^\d{4}-\d{2}-\d{2}$/;

export function estUnJour(valeur: unknown): valeur is string {
  if (typeof valeur !== "string" || !JOUR.test(valeur)) return false;
  const date = new Date(`${valeur}T12:00:00Z`);
  return !Number.isNaN(date.getTime()) && date.toISOString().startsWith(valeur);
}

const enDate = (jour: string) => new Date(`${jour}T12:00:00Z`);

export function ajouterJours(jour: string, nombre: number): string {
  const date = enDate(jour);
  date.setUTCDate(date.getUTCDate() + nombre);
  return date.toISOString().slice(0, 10);
}

export const lundiDe = (jour: string) => ajouterJours(jour, -((enDate(jour).getUTCDay() + 6) % 7));

function ecrire(jour: string, options: Intl.DateTimeFormatOptions) {
  return new Intl.DateTimeFormat("fr-FR", { timeZone: "UTC", ...options }).format(enDate(jour));
}

export const jourLong = (jour: string) =>
  ecrire(jour, { weekday: "long", day: "numeric", month: "short" });
export const jourAnnee = (jour: string) =>
  ecrire(jour, { day: "numeric", month: "long", year: "numeric" });
export const jourCourt = (jour: string) => ecrire(jour, { weekday: "long", day: "numeric" });
export const nomDuJour = (jour: string) => ecrire(jour, { weekday: "short" }).replace(".", "");

export function semaine(du: string, au: string) {
  const memeMois = du.slice(0, 7) === au.slice(0, 7);
  const debut = ecrire(du, memeMois ? { day: "numeric" } : { day: "numeric", month: "long" });
  return `Semaine du ${debut} au ${ecrire(au, { day: "numeric", month: "long" })}`;
}

export function jourDe(moment: string | Date, fuseau: string): string {
  // Le format canadien donne « AAAA-MM-JJ ».
  return new Intl.DateTimeFormat("en-CA", { timeZone: fuseau }).format(new Date(moment));
}

export function heure(moment: string, fuseau: string) {
  return new Intl.DateTimeFormat("fr-FR", { timeZone: fuseau, timeStyle: "short" }).format(
    new Date(moment),
  );
}

export function momentLong(moment: string, fuseau: string) {
  return new Intl.DateTimeFormat("fr-FR", {
    timeZone: fuseau,
    day: "numeric",
    month: "long",
    hour: "2-digit",
    minute: "2-digit",
  }).format(new Date(moment));
}

export const jourDeLaFiche = (fiche: Fiche, fuseau: string) =>
  fiche.date_entretien ?? (fiche.debut ? jourDe(fiche.debut, fuseau) : null);

export function horaire(fiche: Fiche, fuseau: string) {
  const debut = fiche.debut ? heure(fiche.debut, fuseau) : null;
  const fin = fiche.fin ? heure(fiche.fin, fuseau) : null;
  if (debut && fin) return `${debut} à ${fin}`;
  return debut ?? (fin ? `fin à ${fin}` : "Sans heure");
}

export const NOMS_ETATS: Record<EtatFiche, string> = {
  valide: "Valide",
  invalide: "Invalide",
  a_evaluer: "À évaluer",
  partiel: "Partielle",
  refus: "Refus",
  statut_vide: "Statut vide",
};

export function etatDe(fiche: Fiche): EtatFiche {
  if (fiche.validite) return fiche.validite;
  return fiche.statut === "partiel" || fiche.statut === "refus" ? fiche.statut : "statut_vide";
}

export const nombreDeFiches = (n: number) => `${n} fiche${n > 1 ? "s" : ""}`;

/** Les points de la carte. Les couleurs gardent leur sens ; l'état est aussi écrit. */
export const COULEURS_POINTS: Record<EtatFiche, string> = {
  valide: "border-valide bg-white text-valide",
  invalide: "border-invalide bg-white text-invalide",
  a_evaluer: "border-encre bg-evaluer text-encre",
  partiel: "border-second bg-leger text-encre",
  refus: "border-second bg-leger text-encre",
  statut_vide: "border-second bg-leger text-encre",
};
