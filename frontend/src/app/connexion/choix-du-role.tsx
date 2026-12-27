"use client";

import { useActionState } from "react";

import { Alerte } from "@/composants/ui";

import { entrerEnDemo } from "./demo-actions";

const ROLES = [
  {
    role: "directeur",
    nom: "Directrice",
    voit: "Mme Adjovi voit toute l'enquête, ses quotas et ses réglages.",
  },
  {
    role: "superviseur",
    nom: "Superviseur",
    voit: "Armand voit toutes les équipes et tranche les fiches douteuses.",
  },
  {
    role: "controleur",
    nom: "Contrôleuse",
    voit: "Carine voit les fiches de ses deux agents, Codjo et Aïcha, et les évalue.",
  },
  {
    role: "agent",
    nom: "Agent",
    voit: "Codjo voit seulement ses propres fiches et ses objectifs.",
  },
];

/** En démonstration, à la place du formulaire de connexion. */
export function ChoixDuRole({ motif }: { motif: boolean }) {
  const [etat, action, enCours] = useActionState(entrerEnDemo, {});

  return (
    <form action={action} className="w-full max-w-md border-2 border-encre bg-white p-6">
      <h1 className="mb-2 text-[34px]">Choisissez un rôle</h1>
      <p className="mb-5">Regardez partout : rien n&apos;est enregistré.</p>
      <div className="space-y-3">
        {etat.erreur ? <Alerte>{etat.erreur}</Alerte> : null}
        {!etat.erreur && motif ? (
          <Alerte genre="info">
            Votre visite a expiré, ou la démonstration a été remise à zéro. Choisissez à nouveau
            un rôle.
          </Alerte>
        ) : null}
        {ROLES.map(({ role, nom, voit }) => (
          <button
            key={role}
            type="submit"
            name="role"
            value={role}
            disabled={enCours}
            className="block w-full border-2 border-encre bg-white px-4 py-3 text-left hover:bg-leger disabled:opacity-50"
          >
            <span className="block font-titre text-xl font-bold">{nom}</span>
            <span className="block">{voit}</span>
          </button>
        ))}
      </div>
    </form>
  );
}
