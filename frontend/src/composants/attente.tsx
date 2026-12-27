"use client";

import { useLinkStatus } from "next/link";
import { useFormStatus } from "react-dom";

import { classesBouton } from "./ui";

/**
 * Changer de filtre ou de semaine garde la page affichée : on dit que la suite arrive.
 * À placer dans un lien.
 */
export function Attente() {
  const { pending } = useLinkStatus();
  if (!pending) return null;
  return (
    <span
      role="status"
      className="fixed bottom-3 left-3 z-30 border-2 border-encre bg-white px-3 py-2 font-bold text-encre"
    >
      Chargement…
    </span>
  );
}

export function BoutonFiltrer() {
  const { pending } = useFormStatus();
  return (
    <button type="submit" disabled={pending} className={classesBouton("plein")}>
      {pending ? "Chargement…" : "Filtrer"}
    </button>
  );
}
