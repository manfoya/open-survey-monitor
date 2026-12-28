"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

import { seDeconnecter } from "@/lib/actions";

const PAGES = [
  { adresse: "/admin/enquetes", nom: "Enquêtes" },
  { adresse: "/admin/comptes", nom: "Comptes" },
  { adresse: "/admin/historique", nom: "Historique" },
];

/** Blanche, pour ne pas confondre le portail avec une enquête. */
export function BarreAdmin({ nom }: { nom: string }) {
  const chemin = usePathname();
  return (
    <header className="flex flex-wrap items-center gap-x-7 gap-y-1 border-b-6 border-appli px-4 py-2.5 tab:px-6">
      <span className="font-titre text-xl font-bold">Administration</span>
      <nav aria-label="Portail admin" className="flex gap-1">
        {PAGES.map((page) => (
          <Link
            key={page.adresse}
            href={page.adresse}
            aria-current={chemin === page.adresse ? "page" : undefined}
            className={`flex min-h-11 items-center px-3.5 font-bold ${
              chemin === page.adresse ? "bg-appli text-white" : ""
            }`}
          >
            {page.nom}
          </Link>
        ))}
      </nav>
      <div className="ml-auto flex items-center gap-4 text-[15px]">
        <span className="hidden tab:inline">{nom}</span>
        <Link
          href="/mon-compte"
          aria-current={chemin === "/mon-compte" ? "page" : undefined}
          className="flex min-h-11 items-center underline"
        >
          Mon compte
        </Link>
        <form action={seDeconnecter}>
          <button type="submit" className="min-h-11 underline">
            Se déconnecter
          </button>
        </form>
      </div>
    </header>
  );
}
