import Link from "next/link";

import { Attente } from "@/composants/attente";
import { DetailFiche } from "@/composants/fiche/detail";
import { classesBouton, Interdit } from "@/composants/ui";
import { api } from "@/lib/api";
import { contexte } from "@/lib/contexte";
import { peut } from "@/lib/droits";
import { lireFiche } from "@/lib/fiche";
import type { Adresse } from "@/lib/filtres";
import { jourCourt, jourDeLaFiche, nombreDeFiches, numero } from "@/lib/format";
import type { PageFiches } from "@/lib/types";

const TAILLE = 50;

export default async function AEvaluer({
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
  const { enquete, moi } = ctx;
  if (!peut(moi, "evaluer_soumissions")) return <Interdit />;
  const fuseau = enquete.fuseau_horaire;
  const adresse = await searchParams;
  const demandee = Math.max(1, Math.trunc(Number(adresse.page)) || 1);

  const lire = (page: number) =>
    api<PageFiches>(`/enquetes/${enqueteId}/soumissions/a-evaluer?page=${page}&taille=${TAILLE}`);
  let page = Math.min(demandee, 1_000_000);
  let liste = await lire(page);
  // La dernière page peut se vider à force de décisions.
  if (liste.elements.length === 0 && liste.total > 0) {
    page = Math.ceil(liste.total / TAILLE);
    liste = await lire(page);
  }

  const chemin = `/enquetes/${enqueteId}/a-evaluer`;
  const vers = (fiche?: number, numeroDePage = page) => {
    const champs = new URLSearchParams();
    if (numeroDePage > 1) champs.set("page", String(numeroDePage));
    if (fiche) champs.set("fiche", String(fiche));
    return champs.size ? `${chemin}?${champs}` : chemin;
  };

  // La fiche qu'on vient de décider, pour le confirmer au-dessus de la suivante.
  const faite = /^\d{1,9}$/.test(String(adresse.fait)) ? Number(adresse.fait) : null;
  const ensuite = (autre?: number) =>
    `${vers(autre)}${autre || page > 1 ? "&" : "?"}fait=${fiche?.id}`;

  const voulue = typeof adresse.fiche === "string" ? adresse.fiche : null;
  const choisie = voulue ?? (liste.elements[0] ? String(liste.elements[0].id) : null);
  const fiche = choisie ? await lireFiche(enqueteId, choisie) : null;

  const rang = liste.elements.findIndex((f) => f.id === fiche?.id);
  // La suivante de la liste, sinon la première qui reste.
  const apres = liste.elements[rang + 1] ?? liste.elements.find((f) => f.id !== fiche?.id);

  return (
    <main className="grid tab:grid-cols-[300px_minmax(0,1fr)] pc:grid-cols-[390px_minmax(0,1fr)]">
      <section
        aria-label="Fiches à évaluer"
        className={`min-w-0 border-encre tab:block tab:border-r-2 ${voulue ? "hidden" : ""}`}
      >
        <div className="flex flex-wrap items-baseline gap-3 px-4 py-5">
          <h1 className="text-[34px]">À évaluer</h1>
          <p>{liste.total ? nombreDeFiches(liste.total) : "Tout est traité"}</p>
        </div>
        {faite && !voulue ? (
          <p role="status" className="px-4 pb-4 font-bold text-valide tab:hidden">
            Décision enregistrée pour la fiche {numero(faite)}.
          </p>
        ) : null}
        {liste.total === 0 ? <p className="px-4 pb-4">Aucune fiche à évaluer.</p> : null}
        <ul>
          {liste.elements.map((f) => {
            const jour = jourDeLaFiche(f, fuseau);
            return (
              <li key={f.id} className="border-t border-filet">
                <Link
                  href={vers(f.id)}
                  aria-current={f.id === fiche?.id ? "true" : undefined}
                  className={`flex min-h-20 items-center gap-4 px-4 py-2 ${
                    f.id === fiche?.id ? "tab:bg-leger" : ""
                  }`}
                >
                  <span className="font-titre text-2xl font-bold">{numero(f.id)}</span>
                  <span className="min-w-0 break-words">
                    <strong className="block">{f.problemes?.[0]?.titre ?? "À évaluer"}</strong>
                    <span className="text-[15px]">
                      {f.agent ?? "Sans agent"}, {jour ? jourCourt(jour) : "jour inconnu"}
                    </span>
                  </span>
                  <Attente />
                </Link>
              </li>
            );
          })}
        </ul>
        {liste.total > TAILLE ? (
          <nav aria-label="Pages de la liste" className="flex flex-wrap gap-3 p-4">
            {page > 1 ? (
              <Link href={vers(undefined, page - 1)} className={classesBouton("contour")}>
                Précédentes
              </Link>
            ) : null}
            {page * TAILLE < liste.total ? (
              <Link href={vers(undefined, page + 1)} className={classesBouton("contour")}>
                Suivantes
              </Link>
            ) : null}
          </nav>
        ) : null}
      </section>
      <section
        aria-label="Fiche choisie"
        className={`carnet min-h-[70vh] min-w-0 px-3 pt-4 tab:block tab:px-6 ${voulue ? "" : "hidden"}`}
      >
        {voulue ? (
          <Link
            href={vers()}
            className="mb-3 inline-flex min-h-11 items-center bg-white font-bold underline tab:hidden"
          >
            ← La liste à évaluer
          </Link>
        ) : null}
        {faite && faite !== fiche?.id ? (
          <p role="status" className="mb-3 bg-white font-bold text-valide">
            Décision enregistrée pour la fiche {numero(faite)}.
          </p>
        ) : null}
        {fiche ? (
          <>
            {fiche.actions.length === 0 &&
            fiche.validite === "a_evaluer" &&
            enquete.statut !== "terminee" ? (
              <p className="mb-3 bg-white">Vous ne pouvez pas décider pour cette fiche.</p>
            ) : null}
            <DetailFiche
              enqueteId={enqueteId}
              fiche={fiche}
              fuseau={fuseau}
              ici={vers(fiche.id)}
              suivante={ensuite(apres?.id)}
            />
          </>
        ) : voulue ? (
          <p role="alert">Cette fiche n&apos;existe pas, ou vous ne pouvez pas la voir.</p>
        ) : null}
      </section>
    </main>
  );
}
