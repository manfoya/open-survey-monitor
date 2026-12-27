"use client";

import { useEffect } from "react";

const QUESTION = "Des changements ne sont pas enregistrés. Quitter la page quand même ?";
const vus = new WeakSet<Event>();

/**
 * Tant que « modifie » est vrai, on demande avant de quitter : lien, déconnexion,
 * changement d'enquête (« data-quitte »), fermeture ou rechargement de l'onglet.
 */
export function useNonEnregistre(modifie: boolean) {
  useEffect(() => {
    if (!modifie) return;
    const fermer = (e: BeforeUnloadEvent) => e.preventDefault();
    const appuyer = (e: MouseEvent) => {
      // Une seule question, même avec plusieurs formulaires modifiés.
      if (vus.has(e) || !(e.target as Element).closest?.("a[href], [data-quitte]")) return;
      vus.add(e);
      if (window.confirm(QUESTION)) return;
      e.preventDefault();
      e.stopImmediatePropagation();
    };
    window.addEventListener("beforeunload", fermer);
    document.addEventListener("click", appuyer, true);
    return () => {
      window.removeEventListener("beforeunload", fermer);
      document.removeEventListener("click", appuyer, true);
    };
  }, [modifie]);
}
