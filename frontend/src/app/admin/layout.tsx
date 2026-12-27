import Link from "next/link";

import { api } from "@/lib/api";
import type { Compte } from "@/lib/types";

import { BarreAdmin } from "./barre";

export default async function CadreAdmin({ children }: { children: React.ReactNode }) {
  const compte = await api<Compte>("/auth/moi");
  if (!compte.est_admin) {
    return (
      <main className="p-4 tab:p-6">
        <h1 className="mb-3 text-3xl">Accès refusé</h1>
        <p role="alert" className="mb-4">
          Le portail d&apos;administration est réservé aux comptes admin.
        </p>
        <Link href="/" className="underline">
          Revenir à mon enquête
        </Link>
      </main>
    );
  }
  return (
    <>
      <BarreAdmin nom={compte.username} />
      {children}
    </>
  );
}
