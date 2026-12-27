"use client";

import { useState } from "react";

/** La case « administrateur », avec une confirmation avant d'en créer un. */
export function CaseAdministrateur() {
  const [coche, setCoche] = useState(false);
  return (
    <>
      <label className="flex min-h-11 items-center gap-2.5">
        <input
          type="checkbox"
          name="est_admin"
          className="h-[22px] w-[22px] accent-appli"
          checked={coche}
          onChange={(e) => setCoche(e.target.checked)}
        />
        Compte administrateur
      </label>
      {coche ? (
        <label className="flex items-start gap-2.5 border-2 border-encre bg-probleme px-3 py-2">
          <input type="checkbox" required className="mt-0.5 h-[22px] w-[22px] flex-none accent-appli" />
          <span>
            Je confirme : ce compte pourra créer et désactiver des comptes et régler les enquêtes.
          </span>
        </label>
      ) : null}
    </>
  );
}
