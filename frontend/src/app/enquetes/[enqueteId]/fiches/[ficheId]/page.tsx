import Link from "next/link";

import { DetailFiche } from "@/composants/fiche/detail";
import { contexte } from "@/lib/contexte";
import { lireFiche } from "@/lib/fiche";
import { ecrireFiltres, lireFiltres, type Adresse } from "@/lib/filtres";

export default async function Fiche({
  params,
  searchParams,
}: {
  params: Promise<{ enqueteId: string; ficheId: string }>;
  searchParams: Promise<Adresse>;
}) {
  const { enqueteId, ficheId } = await params;
  const ctx = await contexte(enqueteId);
  if (!ctx) return null;
  const adresse = await searchParams;
  const page = typeof adresse.page === "string" ? { page: adresse.page } : undefined;
  const retour = `/enquetes/${enqueteId}/fiches${ecrireFiltres(lireFiltres(adresse), page)}`;
  const fiche = await lireFiche(enqueteId, ficheId);

  return (
    <main className="carnet min-h-[70vh] px-3 py-4 tab:px-6">
      <div className="mx-auto max-w-3xl space-y-3">
        <Link href={retour} className="inline-flex min-h-11 items-center bg-white font-bold underline">
          ← Toutes les fiches
        </Link>
        {fiche ? (
          <DetailFiche
            enqueteId={enqueteId}
            fiche={fiche}
            fuseau={ctx.enquete.fuseau_horaire}
            ici={`/enquetes/${enqueteId}/fiches/${fiche.id}${ecrireFiltres(lireFiltres(adresse), page)}`}
          />
        ) : (
          <>
            <h1 className="text-3xl">Fiche introuvable</h1>
            <p role="alert">Cette fiche n&apos;existe pas, ou vous ne pouvez pas la voir.</p>
          </>
        )}
      </div>
    </main>
  );
}
