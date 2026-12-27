import Link from "next/link";

import { DetailFiche } from "@/composants/fiche/detail";
import { FiltresFiches } from "@/composants/filtres-fiches";
import { Alerte, Selection, TitreDePage } from "@/composants/ui";
import { api, ErreurApi } from "@/lib/api";
import { contexte } from "@/lib/contexte";
import { lireFiche } from "@/lib/fiche";
import { ecrireFiltres, lireFiltres, parametresApi, type Adresse } from "@/lib/filtres";
import { COULEURS_POINTS, NOMS_ETATS, numero } from "@/lib/format";
import type { AgentFiltrable, EtatFiche, Points, Zone } from "@/lib/types";

import { Fond } from "./fond";

export default async function Carte({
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
  const adresse = await searchParams;
  const filtres = lireFiltres(adresse);
  const base = `/enquetes/${enqueteId}`;
  const chemin = `${base}/carte`;
  const voulue = typeof adresse.fiche === "string" ? adresse.fiche : null;

  const periode = parametresApi({ du: filtres.du, au: filtres.au });
  const agents = await api<AgentFiltrable[]>(`${base}/soumissions/agents`);
  let points: Points | null = null;
  let zones: Zone[] = [];
  let refus = "";
  try {
    [points, zones] = await Promise.all([
      api<Points>(`${base}/soumissions/points?${parametresApi(filtres)}`),
      api<Zone[]>(`${base}/zones-carte?${periode}`),
    ]);
  } catch (erreur) {
    if (!(erreur instanceof ErreurApi) || ![400, 404, 422].includes(erreur.status)) throw erreur;
    refus = erreur.message;
  }
  const fiche = voulue ? await lireFiche(enqueteId, voulue) : null;
  const sansFiche = chemin + ecrireFiltres(filtres);
  const vers = (id: number | string) => chemin + ecrireFiltres(filtres, { fiche: String(id) });

  return (
    <main className={voulue ? "grid pc:grid-cols-[minmax(0,1fr)_420px]" : ""}>
      <div className="min-w-0 space-y-3 px-3 py-5 tab:px-6">
        <TitreDePage>Carte</TitreDePage>
        <FiltresFiches
          chemin={chemin}
          filtres={filtres}
          agents={agents}
          sansAgent={moi.niveau.position === 1}
          avecEtat
        >
          <Selection libelle="État" name="etat" defaultValue={filtres.etat ?? ""}>
            <option value="">Tous</option>
            {(Object.keys(NOMS_ETATS) as EtatFiche[]).map((etat) => (
              <option key={etat} value={etat}>
                {NOMS_ETATS[etat]}
              </option>
            ))}
          </Selection>
        </FiltresFiches>
        {refus ? <Alerte>{refus}</Alerte> : null}
        {points?.coupe ? (
          <Alerte genre="info">
            La carte ne montre que les {points.points.length.toLocaleString("fr-FR")} premières
            fiches. Filtrez la période ou l&apos;agent.
          </Alerte>
        ) : null}
        {points && points.points.length === 0 ? (
          <p>Aucune fiche à placer sur la carte.</p>
        ) : null}
        <Fond
          points={points?.points ?? []}
          zones={zones}
          choisie={fiche?.id ?? null}
          cadrage={ecrireFiltres(filtres)}
          adresse={sansFiche}
        />
        <ul aria-label="Légende" className="flex flex-wrap gap-2 text-[15px]">
          {(["valide", "a_evaluer", "invalide", "partiel"] as const).map((etat) => (
            <li key={etat} className={`border-2 px-2 font-bold ${COULEURS_POINTS[etat]}`}>
              {etat === "partiel" ? "Partielle, refus ou statut vide" : NOMS_ETATS[etat]}
            </li>
          ))}
        </ul>
        {points && points.sans_position.length > 0 ? (
          <section aria-label="Fiches sans position" className="space-y-2">
            <h2 className="text-xl">Sans position ({points.sans_position.length})</h2>
            {points.sans_position_coupe ? (
              <Alerte genre="info">La liste est coupée : filtrez la période ou l&apos;agent.</Alerte>
            ) : null}
            <ul className="flex max-h-48 flex-wrap gap-2 overflow-y-auto p-1">
              {points.sans_position.map((f) => (
                <li key={f.id}>
                  <Link
                    href={vers(f.id)}
                    scroll={false}
                    aria-current={f.id === fiche?.id ? "true" : undefined}
                    aria-label={`Fiche ${numero(f.id)}, ${NOMS_ETATS[f.etat]}, ${f.agent ?? "sans agent"}`}
                    className={`grid min-h-11 min-w-16 place-items-center border-2 px-2 font-bold ${COULEURS_POINTS[f.etat]}`}
                  >
                    {numero(f.id)}
                  </Link>
                </li>
              ))}
            </ul>
          </section>
        ) : null}
      </div>
      {voulue ? (
        <section
          id="fiche"
          aria-label="Fiche choisie"
          className="carnet min-w-0 border-t-2 border-encre px-3 py-4 tab:px-6 pc:border-t-0 pc:border-l-2"
        >
          <Link
            href={sansFiche}
            scroll={false}
            className="mb-3 inline-flex min-h-11 items-center bg-white font-bold underline"
          >
            Fermer la fiche
          </Link>
          {fiche ? (
            <DetailFiche
              enqueteId={enqueteId}
              fiche={fiche}
              fuseau={enquete.fuseau_horaire}
              ici={vers(fiche.id)}
              surLaCarte
            />
          ) : (
            <p role="alert">Cette fiche n&apos;existe pas, ou vous ne pouvez pas la voir.</p>
          )}
        </section>
      ) : null}
    </main>
  );
}
