"use client";

import { useId, useState, type ReactNode } from "react";

import { classesBouton } from "./ui";

/** Sur téléphone, les filtres se déplient ; au-delà, ils sont toujours là. */
export function RepliFiltres({ actifs, children }: { actifs: number; children: ReactNode }) {
  const [ouvert, setOuvert] = useState(false);
  const id = useId();
  return (
    <div>
      <button
        type="button"
        aria-expanded={ouvert}
        aria-controls={id}
        onClick={() => setOuvert(!ouvert)}
        className={`${classesBouton("contour")} tab:hidden`}
      >
        Filtres{actifs ? ` : ${actifs} actif${actifs > 1 ? "s" : ""}` : ""}
      </button>
      <div id={id} className={`tab:mt-0 tab:block ${ouvert ? "mt-3" : "hidden"}`}>
        {children}
      </div>
    </div>
  );
}
