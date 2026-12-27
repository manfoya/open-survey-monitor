"use client";

import { useState, useTransition } from "react";

import { Alerte, Bouton } from "@/composants/ui";

import { importerVariables, type Import } from "./actions";

export function Importer({ enqueteId }: { enqueteId: number }) {
  const [erreur, setErreur] = useState("");
  const [resume, setResume] = useState<Import | null>(null);
  const [enCours, demarrer] = useTransition();

  function importer() {
    setErreur("");
    setResume(null);
    demarrer(async () => {
      const resultat = await importerVariables(enqueteId);
      setErreur(resultat.erreur ?? "");
      setResume(resultat.resume);
    });
  }

  return (
    <div className="max-w-2xl space-y-2">
      <Bouton onClick={importer} disabled={enCours}>
        {enCours ? "Import en cours…" : "Importer les variables depuis la source"}
      </Bouton>
      <p className="text-[15px]">Les réglages déjà faits sont gardés.</p>
      {erreur ? <Alerte>{erreur}</Alerte> : null}
      {resume ? (
        <Alerte genre="reussite">
          {resume.importees} variables lues, {resume.nouvelles.length} nouvelles,{" "}
          {resume.absentes.length} disparues de la source.
        </Alerte>
      ) : null}
    </div>
  );
}
