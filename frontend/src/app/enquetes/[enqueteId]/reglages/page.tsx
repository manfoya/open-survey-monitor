import Link from "next/link";

import { Attente } from "@/composants/attente";
import { Interdit, TitreDePage } from "@/composants/ui";
import { contexte } from "@/lib/contexte";
import { PARTIES_REGLAGES } from "@/lib/droits";
import type { Adresse } from "@/lib/filtres";

import { Controles } from "./controles";
import { Exports } from "./exports";
import { Niveaux } from "./niveaux";
import { Synchro } from "./synchro";
import { Variables } from "./variables";
import { Zones } from "./zones";

const CONTENUS = {
  controles: Controles,
  variables: Variables,
  zones: Zones,
  niveaux: Niveaux,
  synchro: Synchro,
  exports: Exports,
};

export default async function Reglages({
  params,
  searchParams,
}: {
  params: Promise<{ enqueteId: string }>;
  searchParams: Promise<Adresse>;
}) {
  const { enqueteId } = await params;
  const ctx = await contexte(enqueteId);
  // Le cadre affiche déjà le refus.
  if (!ctx) return null;
  const adresse = await searchParams;
  const visibles = PARTIES_REGLAGES.filter((p) => p.visible(ctx.moi));
  const choisie = adresse.partie ? visibles.find((p) => p.cle === adresse.partie) : visibles[0];
  if (!choisie) return <Interdit />;
  const Contenu = CONTENUS[choisie.cle as keyof typeof CONTENUS];

  return (
    <main className="space-y-4 px-3 py-5 tab:px-6">
      <TitreDePage>Réglages</TitreDePage>
      <nav aria-label="Parties des réglages" className="flex flex-wrap gap-y-1.5">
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
            <Attente />
          </Link>
        ))}
      </nav>
      <Contenu
        enquete={ctx.enquete}
        moi={ctx.moi}
        adresse={adresse}
        lectureSeule={ctx.enquete.statut === "terminee"}
      />
    </main>
  );
}
