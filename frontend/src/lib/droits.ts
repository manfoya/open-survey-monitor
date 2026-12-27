/**
 * Ce qui s'affiche selon les droits renvoyés par le serveur, jamais selon le nom d'un
 * niveau. Cela ne protège rien : c'est le serveur qui autorise ou refuse.
 */
import type { Droit, Moi } from "./types";

export function peut(moi: Moi, droit: Droit): boolean {
  return moi.niveau.position === 1 || moi.niveau.droits.includes(droit);
}

type Partie = { cle: string; nom: string; visible: (moi: Moi) => boolean };

export const PARTIES_REGLAGES: Partie[] = [
  { cle: "controles", nom: "Contrôles", visible: (moi) => peut(moi, "gerer_regles") },
  { cle: "variables", nom: "Variables", visible: (moi) => peut(moi, "gerer_regles") },
  { cle: "zones", nom: "Zones", visible: (moi) => peut(moi, "gerer_zones") },
  { cle: "niveaux", nom: "Niveaux", visible: (moi) => moi.niveau.position === 1 },
  { cle: "synchro", nom: "Synchro", visible: (moi) => peut(moi, "gerer_regles") },
  { cle: "exports", nom: "Exports", visible: (moi) => moi.niveau.position === 1 },
];

const pourTous = () => true;

/** Toujours dans cet ordre. */
export const ONGLETS: Partie[] = [
  { cle: "suivi", nom: "Suivi", visible: pourTous },
  { cle: "a-evaluer", nom: "À évaluer", visible: (moi) => peut(moi, "evaluer_soumissions") },
  { cle: "fiches", nom: "Fiches", visible: pourTous },
  { cle: "carte", nom: "Carte", visible: pourTous },
  { cle: "quotas", nom: "Quotas", visible: pourTous },
  { cle: "equipe", nom: "Équipe", visible: (moi) => peut(moi, "gerer_membres") },
  { cle: "messages", nom: "Messages", visible: pourTous },
  {
    cle: "reglages",
    nom: "Réglages",
    visible: (moi) => PARTIES_REGLAGES.some((partie) => partie.visible(moi)),
  },
];

export function ongletsDe(moi: Moi): { cle: string; nom: string }[] {
  return ONGLETS.filter((o) => o.visible(moi)).map(({ cle, nom }) => ({ cle, nom }));
}
