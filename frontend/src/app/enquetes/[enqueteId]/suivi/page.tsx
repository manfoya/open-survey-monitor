import Link from "next/link";

import { Attente } from "@/composants/attente";
import { AVIS_RETARD } from "@/composants/synchros";
import { Alerte, classesBouton, TitreDePage } from "@/composants/ui";
import { api } from "@/lib/api";
import { contexte } from "@/lib/contexte";
import { peut } from "@/lib/droits";
import {
  ajouterJours,
  estUnJour,
  horaire,
  jourCourt,
  jourDe,
  lundiDe,
  momentLong,
  nombreDeFiches,
  nomDuJour,
  numero,
  semaine,
} from "@/lib/format";
import type { AgentsParJour, AvisSynchro, Bilan, PageFiches, Synchro } from "@/lib/types";

/** Une ligne du tableau : un membre, ou les fiches sans agent (niveau 1). */
type Ligne = { cle: string; nom: string; retire: boolean; bilan: Bilan };

async function DerniereSynchro({ enqueteId, fuseau }: { enqueteId: string; fuseau: string }) {
  const [synchros, avis] = await Promise.all([
    api<Synchro[]>(`/enquetes/${enqueteId}/synchros`),
    api<AvisSynchro>(`/enquetes/${enqueteId}/synchros/avis`),
  ]);
  const retard = avis.retard ? <Alerte genre="info">{AVIS_RETARD[avis.retard]}</Alerte> : null;
  const derniere = synchros.find((s) => s.etat === "reussie" || s.etat === "echec");
  if (!derniere) return retard ?? <p>{AVIS_RETARD.aucune}</p>;
  const quand = momentLong(derniere.fin ?? derniere.demandee_le, fuseau);
  const illisibles = derniere.illisibles;
  return (
    <div className="space-y-1">
      {retard}
      {derniere.etat === "echec" ? (
        <Alerte>
          <strong>Dernière synchro en échec, le {quand}.</strong>
          {derniere.erreur ? ` ${derniere.erreur}` : null}
        </Alerte>
      ) : (
        <p>
          Dernière synchro le {quand}.{derniere.erreur ? ` ${derniere.erreur}` : null}
        </p>
      )}
      {illisibles > 0 ? (
        <details>
          <summary className="min-h-11 cursor-pointer py-2">
            <strong>
              {illisibles} fiche{illisibles > 1 ? "s" : ""} illisible{illisibles > 1 ? "s" : ""}
            </strong>{" "}
            : <span className="underline">voir lesquelles</span>
          </summary>
          <ul className="border-2 border-encre">
            {derniere.fiches_illisibles.map((f) => (
              <li key={f.id_source} className="border-b border-filet px-3 py-1.5 last:border-b-0">
                <strong className="break-all">{f.id_source}</strong> : {f.raison}
              </li>
            ))}
          </ul>
          {illisibles > derniere.fiches_illisibles.length ? (
            <p>Seules les {derniere.fiches_illisibles.length} premières sont listées.</p>
          ) : null}
        </details>
      ) : null}
    </div>
  );
}

async function Jour({
  enqueteId,
  ligne,
  jour,
  fuseau,
}: {
  enqueteId: string;
  ligne: Ligne;
  jour: string;
  fuseau: string;
}) {
  const compte = ligne.bilan.jours.find((j) => j.jour === jour) ?? { total: 0, a_evaluer: 0 };
  const qui = ligne.cle === "sans" ? "sans_membre=true" : `membre_id=${ligne.cle}`;
  const fiches = compte.a_evaluer
    ? await api<PageFiches>(
        `/enquetes/${enqueteId}/soumissions?${qui}&du=${jour}&au=${jour}&validite=a_evaluer&taille=200`,
      )
    : null;
  return (
    <>
      <h2 className="text-2xl break-words">
        {ligne.nom}, {jourCourt(jour)}
      </h2>
      <p className="mb-4">
        {compte.total === 0
          ? "Aucune fiche reçue."
          : `${nombreDeFiches(compte.total)} reçue${compte.total > 1 ? "s" : ""}, dont ${compte.a_evaluer} à évaluer.`}
      </p>
      <ul className="space-y-3">
        {fiches?.elements.map((f) => (
          <li key={f.id}>
            <Link
              href={`/enquetes/${enqueteId}/fiches/${f.id}`}
              className="flex min-h-16 items-center gap-4 border-2 border-encre bg-white px-4 py-2"
            >
              <span className="font-titre text-2xl font-bold">{numero(f.id)}</span>
              <span className="min-w-0">
                <strong className="block">{f.problemes?.[0]?.titre ?? "À évaluer"}</strong>
                <span className="text-[15px]">
                  {horaire(f, fuseau)}
                  {f.zones.length ? `, ${f.zones.map((z) => z.nom).join(", ")}` : ""}
                </span>
              </span>
            </Link>
          </li>
        ))}
      </ul>
      {compte.total > 0 ? (
        <p className="mt-4">
          <Link
            href={`/enquetes/${enqueteId}/fiches?agent=${ligne.cle}&du=${jour}&au=${jour}`}
            className={classesBouton("contour")}
          >
            Toutes les fiches de ce jour
          </Link>
        </p>
      ) : null}
    </>
  );
}

export default async function Suivi({
  params,
  searchParams,
}: {
  params: Promise<{ enqueteId: string }>;
  searchParams: Promise<{ semaine?: string; agent?: string; jour?: string }>;
}) {
  const { enqueteId } = await params;
  const ctx = await contexte(enqueteId);
  // Le cadre affiche déjà le refus.
  if (!ctx) return null;
  const { enquete, moi } = ctx;
  const fuseau = enquete.fuseau_horaire;
  const demande = await searchParams;

  const courante = lundiDe(jourDe(new Date(), fuseau));
  const voulue = estUnJour(demande.semaine) ? lundiDe(demande.semaine) : courante;
  const lundi = voulue > courante ? courante : voulue;
  const dimanche = ajouterJours(lundi, 6);
  const tableau = await api<AgentsParJour>(
    `/enquetes/${enqueteId}/soumissions/agents-par-jour?du=${lundi}&au=${dimanche}`,
  );

  const lignes: Ligne[] = tableau.membres.map((m) => ({
    cle: String(m.membre_id),
    nom: m.agent,
    retire: m.retire,
    bilan: m,
  }));
  const sansAgent: Ligne | null = tableau.sans_membre?.total
    ? { cle: "sans", nom: "Sans agent", retire: false, bilan: tableau.sans_membre }
    : null;
  // Le dimanche n'apparaît que s'il a des fiches, donc aussi quand certaines y attendent.
  const dimancheUtile = [tableau, tableau.sans_membre].some((b) => (b?.jours[6]?.total ?? 0) > 0);
  const jours = tableau.jours.map((j) => j.jour).slice(0, dimancheUtile ? 7 : 6);

  const choisie = [...lignes, ...(sansAgent ? [sansAgent] : [])].find(
    (l) => l.cle === demande.agent,
  );
  const jour = estUnJour(demande.jour) && jours.includes(demande.jour) ? demande.jour : null;
  const adresse = `/enquetes/${enqueteId}/suivi?semaine=${lundi}`;

  const rangee = (ligne: Ligne) => (
    <tr key={ligne.cle} className="border-b border-filet">
      <th scope="row" className="max-w-22 px-1.5 py-1 text-left break-words tab:max-w-none tab:px-4">
        {ligne.nom}
        {ligne.retire ? <span className="block text-[15px] font-normal">retiré</span> : null}
      </th>
      {jours.map((j) => {
        const { total, a_evaluer } = ligne.bilan.jours.find((c) => c.jour === j)!;
        const ici = choisie?.cle === ligne.cle && jour === j;
        return (
          <td
            key={j}
            className={`border-l border-filet p-0 text-center ${a_evaluer ? "bg-evaluer" : ""}`}
          >
            <Link
              href={`${adresse}&agent=${ligne.cle}&jour=${j}#jour`}
              aria-current={ici ? "true" : undefined}
              aria-label={`${ligne.nom}, ${jourCourt(j)} : ${nombreDeFiches(total)}${
                a_evaluer ? `, ${a_evaluer} à évaluer` : ""
              }`}
              className={`flex min-h-14 flex-col items-center justify-center px-0.5 py-1 ${
                ici ? "outline-3 -outline-offset-3 outline-encre" : ""
              }`}
            >
              <span className="font-titre text-xl">{total}</span>
              {a_evaluer ? (
                <strong className="text-[15px] leading-tight">
                  {a_evaluer} <span className="tab:hidden">à voir</span>
                  <span className="hidden tab:inline">à évaluer</span>
                </strong>
              ) : null}
              <Attente />
            </Link>
          </td>
        );
      })}
    </tr>
  );

  return (
    <main className="grid pc:grid-cols-[minmax(0,1fr)_360px]">
      <section className="min-w-0 space-y-4 px-2.5 py-5 tab:px-6">
        <div className="flex flex-wrap items-baseline gap-x-4 gap-y-1">
          <TitreDePage>Suivi</TitreDePage>
          <p className="text-lg">{semaine(lundi, dimanche)}</p>
        </div>
        <nav aria-label="Semaines" className="flex flex-wrap gap-3">
          <Link
            href={`/enquetes/${enqueteId}/suivi?semaine=${ajouterJours(lundi, -7)}`}
            className={classesBouton("contour")}
          >
            Semaine précédente
            <Attente />
          </Link>
          {lundi < courante ? (
            <Link
              href={`/enquetes/${enqueteId}/suivi?semaine=${ajouterJours(lundi, 7)}`}
              className={classesBouton("contour")}
            >
              Semaine suivante
              <Attente />
            </Link>
          ) : null}
        </nav>
        {peut(moi, "gerer_regles") ? (
          <DerniereSynchro enqueteId={enqueteId} fuseau={fuseau} />
        ) : null}

        {lignes.length === 0 && !sansAgent ? (
          <p>Aucun agent ni aucune fiche à afficher.</p>
        ) : (
          <>
            {tableau.total === 0 && !sansAgent ? <p>Aucune fiche cette semaine.</p> : null}
            <div className="overflow-x-auto">
              <table className="w-full border-collapse border-2 border-encre">
                <caption className="sr-only">Fiches par agent et par jour</caption>
                <thead className="border-b-2 border-encre bg-leger">
                  <tr>
                    <th scope="col" className="px-1.5 py-3 text-left tab:px-4">
                      Agent
                    </th>
                    {jours.map((j) => (
                      <th key={j} scope="col" className="border-l border-filet px-0 capitalize tab:px-1">
                        {nomDuJour(j)}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>{lignes.map(rangee)}</tbody>
                <tfoot className="border-t-2 border-encre">
                  <tr className="border-b border-filet">
                    <th scope="row" className="px-1.5 py-3 text-left tab:px-4">
                      Total
                    </th>
                    {jours.map((j) => (
                      <td
                        key={j}
                        className="border-l border-filet text-center font-titre text-xl font-bold"
                      >
                        {tableau.jours.find((c) => c.jour === j)!.total}
                      </td>
                    ))}
                  </tr>
                  {sansAgent ? rangee(sansAgent) : null}
                </tfoot>
              </table>
            </div>
            <p>
              <strong className="bg-evaluer px-2 py-0.5">En jaune</strong> les jours où il reste des
              fiches à évaluer.
            </p>
          </>
        )}
        {tableau.sans_date.total > 0 ? (
          <p>
            {nombreDeFiches(tableau.sans_date.total)} sans jour, hors du tableau (dont{" "}
            {tableau.sans_date.a_evaluer} à évaluer).
          </p>
        ) : null}
      </section>
      <section
        id="jour"
        aria-label="Fiches du jour choisi"
        className="carnet min-w-0 border-t-2 border-encre px-4 py-5 tab:px-6 pc:border-t-0 pc:border-l-2"
      >
        {choisie && jour ? (
          <Jour enqueteId={enqueteId} ligne={choisie} jour={jour} fuseau={fuseau} />
        ) : (
          <p>Touchez une case du tableau pour voir les fiches à évaluer.</p>
        )}
      </section>
    </main>
  );
}
