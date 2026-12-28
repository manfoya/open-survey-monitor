import Link from "next/link";
import { redirect } from "next/navigation";

import { Bouton } from "@/composants/ui";
import { seDeconnecter } from "@/lib/actions";
import { api } from "@/lib/api";
import type { Compte, Enquete } from "@/lib/types";

export default async function SansEnquete() {
  const compte = await api<Compte>("/auth/moi");
  if (compte.est_admin || (await api<Enquete[]>("/enquetes/")).length > 0) redirect("/");

  return (
    <main className="mx-auto max-w-xl p-4 tab:p-6">
      <h1 className="mb-3 text-3xl">Aucune enquête</h1>
      <p className="mb-2">Le compte « {compte.username} » n&apos;est rattaché à aucune enquête.</p>
      <p className="mb-5">
        Demandez à votre responsable ou à l&apos;administrateur de vous ajouter.
      </p>
      <p className="mb-5">
        <Link href="/mon-compte" className="underline">
          Mon compte
        </Link>
      </p>
      <form action={seDeconnecter}>
        <Bouton type="submit">Se déconnecter</Bouton>
      </form>
    </main>
  );
}
