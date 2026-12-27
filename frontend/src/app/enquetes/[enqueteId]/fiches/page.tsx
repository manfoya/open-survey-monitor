import Link from "next/link";

import { Attente } from "@/composants/attente";
import { FiltresFiches } from "@/composants/filtres-fiches";
import { Alerte, classesBouton, TitreDePage } from "@/composants/ui";
import { api, ErreurApi } from "@/lib/api";
import { contexte } from "@/lib/contexte";
import { peut } from "@/lib/droits";
import { ecrireFiltres, lireFiltres, parametresApi, type Adresse } from "@/lib/filtres";
import {
  etatDe,
  horaire,
  jourDeLaFiche,
  jourCourt,
  NOMS_ETATS,
  nombreDeFiches,
  numero,
} from "@/lib/format";
import type { AgentFiltrable, EtatFiche, Nombres, PageFiches } from "@/lib/types";

const TAILLE = 50;

const ECHECS_EXPORT: Record<string, string> = {
  refus: "Vos droits ne permettent pas d'exporter les fiches.",
  demo: "Démonstration : rien n'est enregistré.",
  trop: "Export refusé : trop de fiches ou dates incohérentes. Filtrez la période.",
  panne: "L'export a échoué, réessayez.",
};

const COULEURS: Partial<Record<EtatFiche, string>> = {
  valide: "text-valide",
  invalide: "text-invalide",
  a_evaluer: "bg-evaluer",
};

/** Les états comptés par l'API ; les trois derniers ne s'affichent que s'il y en a. */
const ONGLETS: { etat: EtatFiche; nom: string; compte: keyof Nombres; toujours?: boolean }[] = [
  { etat: "a_evaluer", nom: "À évaluer", compte: "a_evaluer", toujours: true },
  { etat: "valide", nom: "Valides", compte: "valides", toujours: true },
  { etat: "invalide", nom: "Invalides", compte: "invalides", toujours: true },
  { etat: "partiel", nom: "Partielles", compte: "partielles" },
  { etat: "refus", nom: "Refus", compte: "refus" },
  { etat: "statut_vide", nom: "Statut vide", compte: "statuts_vides" },
];

const COLONNES =
  "grid grid-cols-[4rem_minmax(0,1fr)_auto] items-center gap-x-3 px-3 tab:grid-cols-[4rem_minmax(0,1.2fr)_minmax(0,1fr)_minmax(0,1fr)_minmax(0,1fr)_6.5rem]";

export default async function Fiches({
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
  const fuseau = enquete.fuseau_horaire;
  const adresse = await searchParams;
  const filtres = lireFiltres(adresse);
  const page = Math.max(1, Math.trunc(Number(adresse.page)) || 1);
  const base = `/enquetes/${enqueteId}`;
  const chemin = `${base}/fiches`;

  const agents = await api<AgentFiltrable[]>(`${base}/soumissions/agents`);
  let liste: PageFiches | null = null;
  let nombres: Nombres | null = null;
  let refus = "";
  try {
    const demande = parametresApi(filtres);
    // Les nombres des onglets ne dépendent pas de l'état choisi.
    const sansEtat = parametresApi({ ...filtres, etat: undefined });
    [liste, nombres] = await Promise.all([
      api<PageFiches>(
        `${base}/soumissions?${demande}&recentes=true&page=${Math.min(page, 1_000_000)}&taille=${TAILLE}`,
      ),
      api<Nombres>(`${base}/soumissions/nombres?${sansEtat}`),
    ]);
  } catch (erreur) {
    if (!(erreur instanceof ErreurApi) || ![400, 404, 422].includes(erreur.status)) throw erreur;
    refus = erreur.message;
  }

  const total = nombres ? Object.values(nombres).reduce((a, b) => a + b, 0) : 0;
  const onglets = [
    { etat: undefined, nom: "Toutes", nombre: total },
    ...ONGLETS.flatMap((o) => {
      const nombre = nombres?.[o.compte] ?? 0;
      return o.toujours || nombre || filtres.etat === o.etat ? [{ ...o, nombre }] : [];
    }),
  ];
  const retour = ecrireFiltres(filtres, page > 1 ? { page: String(page) } : {});

  return (
    <main className="space-y-4 px-3 py-5 tab:px-6">
      <TitreDePage
        action={
          peut(moi, "exporter_fiches") ? (
            // Un lien ordinaire : Next ne doit pas demander le fichier à l'avance.
            <a href={`${chemin}/export${ecrireFiltres(filtres)}`} className={classesBouton("contour")}>
              Exporter vers Excel
            </a>
          ) : null
        }
      >
        Fiches
      </TitreDePage>
      {typeof adresse.export === "string" && ECHECS_EXPORT[adresse.export] ? (
        <Alerte>{ECHECS_EXPORT[adresse.export]}</Alerte>
      ) : null}
      {nombres ? (
        <nav aria-label="État des fiches" className="flex flex-wrap gap-y-1.5">
          {onglets.map((o) => (
            <Link
              key={o.nom}
              href={chemin + ecrireFiltres({ ...filtres, etat: o.etat })}
              aria-current={filtres.etat === o.etat ? "true" : undefined}
              className={`-mr-0.5 flex min-h-11 items-center border-2 border-encre px-3 font-bold ${
                filtres.etat === o.etat ? "bg-encre text-white" : ""
              }`}
            >
              {o.nom} ({o.nombre})
              <Attente />
            </Link>
          ))}
        </nav>
      ) : null}
      <FiltresFiches
        chemin={chemin}
        filtres={filtres}
        agents={agents}
        sansAgent={moi.niveau.position === 1}
      >
        {filtres.etat ? <input type="hidden" name="etat" value={filtres.etat} /> : null}
      </FiltresFiches>

      {refus ? <Alerte>{refus}</Alerte> : null}
      {liste && liste.elements.length === 0 ? <p>Aucune fiche à afficher.</p> : null}
      {liste && liste.elements.length > 0 ? (
        <div className="border-2 border-encre">
          <div
            aria-hidden="true"
            className={`${COLONNES} hidden border-b-2 border-encre bg-leger py-3 font-bold tab:grid`}
          >
            <span>Fiche</span>
            <span>Agent</span>
            <span>Jour</span>
            <span>Horaire</span>
            <span>Zone</span>
            <span>État</span>
          </div>
          <ul aria-label="Liste des fiches">
            {liste.elements.map((f) => {
              const jour = jourDeLaFiche(f, fuseau);
              const etat = etatDe(f);
              return (
                <li key={f.id} className="border-b border-filet last:border-b-0">
                  <Link href={`${chemin}/${f.id}${retour}`} className={`${COLONNES} min-h-16 py-2`}>
                    <span className="font-titre text-2xl font-bold">{numero(f.id)}</span>
                    <span className="min-w-0 break-words">
                      <span className="font-bold tab:font-normal">{f.agent ?? "Sans agent"}</span>
                      <span className="block text-[15px] tab:hidden">
                        {jour ? jourCourt(jour) : "Jour inconnu"}, {horaire(f, fuseau)}
                      </span>
                    </span>
                    <span className="hidden tab:block">{jour ? jourCourt(jour) : "Inconnu"}</span>
                    <span className="hidden tab:block">{horaire(f, fuseau)}</span>
                    <span className="hidden tab:block">
                      {f.zones.map((z) => z.nom).join(", ") || "Aucune zone"}
                    </span>
                    <strong className={`justify-self-start px-1.5 ${COULEURS[etat] ?? ""}`}>
                      {NOMS_ETATS[etat]}
                    </strong>
                    <Attente />
                  </Link>
                </li>
              );
            })}
          </ul>
        </div>
      ) : null}

      {liste && liste.total > 0 ? (
        <div className="flex flex-wrap items-center justify-between gap-3">
          <p>
            {nombreDeFiches(liste.total)}
            {liste.total > TAILLE ? `, page ${page} sur ${Math.ceil(liste.total / TAILLE)}` : ""}
          </p>
          <nav aria-label="Pages de la liste" className="flex gap-3">
            {page > 1 ? (
              <Link
                href={chemin + ecrireFiltres(filtres, { page: String(page - 1) })}
                className={classesBouton("contour")}
              >
                Précédentes
                <Attente />
              </Link>
            ) : null}
            {page * TAILLE < liste.total ? (
              <Link
                href={chemin + ecrireFiltres(filtres, { page: String(page + 1) })}
                className={classesBouton("contour")}
              >
                Suivantes
                <Attente />
              </Link>
            ) : null}
          </nav>
        </div>
      ) : null}
    </main>
  );
}
