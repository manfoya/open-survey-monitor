import Link from "next/link";

import { BarreAdmin } from "@/app/admin/barre";
import { Bouton, TitreDePage } from "@/composants/ui";
import { seDeconnecter } from "@/lib/actions";
import { api } from "@/lib/api";
import type { Compte } from "@/lib/types";

import { FormulaireMotDePasse } from "./formulaire";

export default async function MonCompte() {
  const compte = await api<Compte>("/auth/moi");
  return (
    <>
      {compte.est_admin ? <BarreAdmin nom={compte.username} /> : null}
      <main className="mx-auto max-w-xl space-y-5 p-4 tab:p-6">
        {compte.est_admin ? null : (
          <Link href="/" className="inline-flex min-h-11 items-center underline">
            Revenir à l&apos;application
          </Link>
        )}
        <TitreDePage>Mon compte</TitreDePage>
        <p>Vous êtes connecté avec le compte « {compte.username} ».</p>
        <h2 className="text-2xl">Changer mon mot de passe</h2>
        <FormulaireMotDePasse />
        {compte.est_admin ? null : (
          <form action={seDeconnecter}>
            <Bouton type="submit" variante="contour">
              Se déconnecter
            </Bouton>
          </form>
        )}
      </main>
    </>
  );
}
