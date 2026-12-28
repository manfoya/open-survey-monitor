"use client";

import { useActionState } from "react";

import { Alerte, Bouton, Champ } from "@/composants/ui";

import { changerMotDePasse } from "./actions";

export function FormulaireMotDePasse() {
  const [etat, action, enCours] = useActionState(changerMotDePasse, {});

  return (
    <form action={action} className="space-y-4">
      {etat.erreur ? <Alerte>{etat.erreur}</Alerte> : null}
      {etat.reussite ? (
        <Alerte genre="reussite">Mot de passe changé. Vos autres sessions sont fermées.</Alerte>
      ) : null}
      <Champ
        libelle="Mot de passe actuel"
        name="actuel"
        type="password"
        autoComplete="current-password"
        required
      />
      <Champ
        libelle="Nouveau mot de passe"
        name="nouveau"
        type="password"
        autoComplete="new-password"
        required
        aide="8 caractères au minimum."
      />
      <Champ
        libelle="Confirmez le nouveau mot de passe"
        name="confirmation"
        type="password"
        autoComplete="new-password"
        required
      />
      <Bouton type="submit" disabled={enCours}>
        {enCours ? "En cours…" : "Changer le mot de passe"}
      </Bouton>
    </form>
  );
}
