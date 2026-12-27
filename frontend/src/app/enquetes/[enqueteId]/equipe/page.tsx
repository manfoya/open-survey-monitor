import Link from "next/link";

import { ActionEnDialogue } from "@/composants/action-en-dialogue";
import { Attente } from "@/composants/attente";
import { AvisRecalcul } from "@/composants/avis-recalcul";
import { Champ, Interdit, TitreDePage } from "@/composants/ui";
import { contexte } from "@/lib/contexte";
import { peut } from "@/lib/droits";
import { nombreDeFiches } from "@/lib/format";

import { ajouterMembre } from "./actions";
import { ChampsMembre } from "./champs";
import { lireEquipe } from "./donnees";

const COLONNES =
  "grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-3 px-3 tab:grid-cols-[minmax(0,1.3fr)_minmax(0,1fr)_minmax(0,1fr)_minmax(0,0.6fr)_minmax(0,1fr)_4rem]";

export default async function Equipe({ params }: { params: Promise<{ enqueteId: string }> }) {
  const { enqueteId } = await params;
  const ctx = await contexte(enqueteId);
  // Le cadre affiche déjà le refus.
  if (!ctx) return null;
  const { enquete, moi } = ctx;
  if (!peut(moi, "gerer_membres")) return <Interdit />;
  const { personnes, donnables, codes, fiches } = await lireEquipe(enqueteId, moi);

  return (
    <main className="space-y-4 px-3 py-5 tab:px-6">
      <TitreDePage
        action={
          enquete.statut !== "terminee" && donnables.length ? (
            <ActionEnDialogue
              bouton="Ajouter une personne"
              variante="plein"
              titre="Ajouter une personne"
              valider="Ajouter"
              action={ajouterMembre.bind(null, enquete.id)}
            >
              <Champ
                libelle="Identifiant du compte"
                name="username"
                required
                autoComplete="off"
                autoCapitalize="none"
              />
              <ChampsMembre niveaux={donnables} personnes={personnes} codes={codes} />
              <AvisRecalcul fiches={fiches} si="Si des fiches lui sont rattachées" />
            </ActionEnDialogue>
          ) : null
        }
      >
        Équipe
      </TitreDePage>
      {personnes.length <= 1 ? <p>Personne n&apos;est encore placé sous vous.</p> : null}
      <div className="border-2 border-encre">
        <div
          aria-hidden="true"
          className={`${COLONNES} hidden border-b-2 border-encre bg-leger py-3 font-bold tab:grid`}
        >
          <span>Personne</span>
          <span>Niveau</span>
          <span>Chef</span>
          <span>Code</span>
          <span>Zone</span>
          <span>Fiches</span>
        </div>
        <ul aria-label="Liste de l'équipe">
          {personnes.map((p) => {
            const zones = p.zones.map((z) => z.nom).join(", ") || "Aucune";
            return (
              <li key={p.id} className="border-b border-filet last:border-b-0">
                <Link
                  href={`/enquetes/${enqueteId}/equipe/${p.id}`}
                  className={`${COLONNES} min-h-16 py-2`}
                >
                  <span className="min-w-0 break-words">
                    <strong>{p.username}</strong>
                    {p.id === moi.membre_id ? " (vous)" : ""}
                    {p.est_actif ? "" : " (compte désactivé)"}
                    <span className="block text-[15px] tab:hidden">
                      {p.niveau}
                      {p.chef ? `, sous ${p.chef}` : ""}
                      {p.code_agent ? `, code ${p.code_agent}` : ""}, zone : {zones}
                    </span>
                  </span>
                  <span className="hidden break-words tab:block">{p.niveau}</span>
                  <span className="hidden break-words tab:block">{p.chef ?? "–"}</span>
                  <span className="hidden break-words tab:block">{p.code_agent ?? "–"}</span>
                  <span className="hidden break-words tab:block">{zones}</span>
                  <span className="font-titre text-xl font-bold">
                    {p.fiches}
                    <span className="sr-only"> {nombreDeFiches(p.fiches).replace(/^\d+ /, "")}</span>
                  </span>
                  <Attente />
                </Link>
              </li>
            );
          })}
        </ul>
      </div>
    </main>
  );
}
