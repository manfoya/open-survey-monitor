import Link from "next/link";
import { notFound } from "next/navigation";

import { Bouton, Interdit, TitreDePage } from "@/composants/ui";
import { contexte } from "@/lib/contexte";
import { ONGLETS, PARTIES_REGLAGES, peut } from "@/lib/droits";

/** Les pages des étapes 5D et 5E, qui les remplaceront une à une. */
export default async function PageAVenir({
  params,
  searchParams,
}: {
  params: Promise<{ enqueteId: string; onglet: string }>;
  searchParams: Promise<{ partie?: string }>;
}) {
  const { enqueteId, onglet } = await params;
  const page = ONGLETS.find((o) => o.cle === onglet);
  if (!page) notFound();

  const ctx = await contexte(enqueteId);
  // Le cadre affiche déjà le refus.
  if (!ctx) return null;
  if (!page.visible(ctx.moi)) return <Interdit />;

  let parties = null;
  if (onglet === "reglages") {
    const visibles = PARTIES_REGLAGES.filter((p) => p.visible(ctx.moi));
    const demandee = (await searchParams).partie;
    const choisie = demandee ? visibles.find((p) => p.cle === demandee) : visibles[0];
    if (!choisie) return <Interdit />;
    parties = (
      <nav aria-label="Parties des réglages" className="mt-4 flex flex-wrap gap-y-1.5">
        {visibles.map((p) => (
          <Link
            key={p.cle}
            href={`?partie=${p.cle}`}
            aria-current={p.cle === choisie.cle ? "page" : undefined}
            className={`-mr-0.5 flex min-h-11 items-center border-2 border-encre px-4 font-bold ${
              p.cle === choisie.cle ? "bg-encre text-white" : ""
            }`}
          >
            {p.nom}
          </Link>
        ))}
      </nav>
    );
  }

  return (
    <main className="p-4 tab:p-6">
      <TitreDePage
        action={
          onglet === "messages" && peut(ctx.moi, "envoyer_messages") ? (
            <Bouton disabled>Écrire un message</Bouton>
          ) : null
        }
      >
        {page.nom}
      </TitreDePage>
      {parties}
      <p className="mt-4">Bientôt disponible.</p>
    </main>
  );
}
