"use client";

import { usePathname } from "next/navigation";

import { seDeconnecter } from "@/lib/actions";

/** Sur toutes les pages de la démonstration. À la connexion, on choisit déjà un rôle. */
export function BandeauDemo() {
  const chemin = usePathname();
  return (
    <div className="flex min-h-12 flex-wrap items-center justify-between gap-x-4 border-b-2 border-encre bg-probleme px-3 text-encre tab:px-6">
      <p className="py-1 font-bold">Démonstration, données fictives</p>
      {chemin === "/connexion" ? null : (
        <form action={seDeconnecter}>
          <button type="submit" data-quitte className="min-h-11 underline">
            Changer de rôle
          </button>
        </form>
      )}
    </div>
  );
}
