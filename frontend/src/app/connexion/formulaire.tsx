"use client";

import { useActionState, useState } from "react";

import { Alerte, Bouton, Champ } from "@/composants/ui";

import { seConnecter } from "./actions";

export function FormulaireConnexion({ retour, motif }: { retour: string; motif: boolean }) {
  const [etat, action, enCours] = useActionState(seConnecter, {});
  const [visible, setVisible] = useState(false);

  return (
    <form action={action} className="w-full max-w-md border-2 border-encre bg-white p-6">
      <h1 className="mb-5 text-[34px]">Connexion</h1>
      <div className="space-y-4">
        {etat.erreur ? <Alerte>{etat.erreur}</Alerte> : null}
        {!etat.erreur && motif ? (
          <Alerte genre="info">
            Votre session n&apos;est plus valable. Reconnectez-vous. Si votre compte a été
            désactivé, voyez l&apos;administrateur.
          </Alerte>
        ) : null}
        <input type="hidden" name="retour" value={retour} />
        <Champ
          libelle="Identifiant"
          name="username"
          autoComplete="username"
          autoCapitalize="none"
          required
          defaultValue={etat.identifiant}
        />
        <Champ
          libelle="Mot de passe"
          name="password"
          type={visible ? "text" : "password"}
          autoComplete="current-password"
          required
        />
        <label className="flex min-h-11 items-center gap-2.5">
          <input
            type="checkbox"
            className="h-[22px] w-[22px] accent-appli"
            checked={visible}
            onChange={(e) => setVisible(e.target.checked)}
          />
          Afficher le mot de passe
        </label>
        <Bouton type="submit" className="min-h-[54px] w-full" disabled={enCours}>
          {enCours ? "Vérification…" : "Se connecter"}
        </Bouton>
      </div>
      <p className="mt-4 text-[15px]">Mot de passe oublié ? Demandez à l&apos;administrateur.</p>
    </form>
  );
}
