import "server-only";

import { api } from "@/lib/api";
import type { CodesRecus, MembreEquipe, Moi, Niveau } from "@/lib/types";

/** Ce que les deux pages de l'équipe lisent. */
export async function lireEquipe(enqueteId: string, moi: Moi) {
  const base = `/enquetes/${enqueteId}`;
  const [membres, niveaux, codes, recalcul] = await Promise.all([
    api<MembreEquipe[]>(`${base}/equipe`),
    api<Niveau[]>(`${base}/niveaux`),
    api<CodesRecus>(`${base}/valeurs-recues/agent`),
    api<{ fiches: number }>(`${base}/fiches-concernees`),
  ]);
  const personnes = membres.map((m) => {
    const niveau = niveaux.find((n) => n.id === m.niveau_id);
    return { ...m, niveau: niveau?.nom ?? "", position: niveau?.position ?? 0 };
  });
  return {
    base,
    personnes,
    niveaux,
    donnables: niveaux.filter((n) => n.position > moi.niveau.position),
    codes,
    fiches: recalcul.fiches,
  };
}
