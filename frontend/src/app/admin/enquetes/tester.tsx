"use client";

import { useState, useTransition } from "react";

import { Alerte, Bouton } from "@/composants/ui";

import { testerSource } from "../actions";

export function TesterConnexion({ enqueteId }: { enqueteId: number }) {
  const [resultat, setResultat] = useState<{ ok: boolean; message: string }>();
  const [enCours, demarrer] = useTransition();

  return (
    <div className="space-y-3">
      <Bouton
        variante="contour"
        disabled={enCours}
        onClick={() =>
          demarrer(async () => {
            setResultat(undefined);
            setResultat(await testerSource(enqueteId));
          })
        }
      >
        {enCours ? "Test en cours…" : "Tester la connexion"}
      </Bouton>
      {resultat ? (
        <Alerte genre={resultat.ok ? "reussite" : "erreur"}>{resultat.message}</Alerte>
      ) : null}
    </div>
  );
}
