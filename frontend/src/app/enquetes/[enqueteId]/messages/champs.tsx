"use client";

import { useState } from "react";

import { Champ, Selection } from "@/composants/ui";

type Choix = { id: number; nom: string };

export function ChampsMessage({ niveaux, personnes }: { niveaux: Choix[]; personnes: Choix[] }) {
  const [cible, setCible] = useState("tous");
  const options = (choix: Choix[]) =>
    choix.map((c) => (
      <option key={c.id} value={c.id}>
        {c.nom}
      </option>
    ));
  return (
    <>
      <Selection libelle="Destinataires" name="cible" value={cible} onChange={(e) => setCible(e.target.value)}>
        <option value="tous">Toutes les personnes placées sous moi</option>
        {niveaux.length ? <option value="niveau">Un niveau</option> : null}
        <option value="membre">Une personne</option>
      </Selection>
      {cible === "niveau" ? (
        <Selection libelle="Niveau" name="niveau_id" required defaultValue="">
          <option value="" disabled>
            Choisir un niveau
          </option>
          {options(niveaux)}
        </Selection>
      ) : null}
      {cible === "membre" ? (
        <Selection libelle="Personne" name="membre_id" required defaultValue="">
          <option value="" disabled>
            Choisir une personne
          </option>
          {options(personnes)}
        </Selection>
      ) : null}
      <Champ libelle="Titre" name="titre" required maxLength={200} />
      <label className="block font-bold">
        Message
        <textarea
          name="contenu"
          required
          rows={6}
          maxLength={2000}
          className="mt-1.5 block w-full border-2 border-encre bg-white px-3 py-2 text-[17px] font-normal"
        />
      </label>
    </>
  );
}
