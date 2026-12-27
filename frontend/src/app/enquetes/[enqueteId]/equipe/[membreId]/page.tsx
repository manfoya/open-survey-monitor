import Link from "next/link";

import { ActionEnDialogue } from "@/composants/action-en-dialogue";
import { Affectations } from "@/composants/affectations";
import { AvisRecalcul } from "@/composants/avis-recalcul";
import { Interdit, TitreDePage } from "@/composants/ui";
import { api } from "@/lib/api";
import { contexte } from "@/lib/contexte";
import { peut } from "@/lib/droits";
import type { Affectation, ZoneReglee } from "@/lib/types";

import { modifierMembre, retirerMembre } from "../actions";
import { ChampsMembre } from "../champs";
import { lireEquipe } from "../donnees";

export default async function Personne({
  params,
}: {
  params: Promise<{ enqueteId: string; membreId: string }>;
}) {
  const { enqueteId, membreId } = await params;
  const ctx = await contexte(enqueteId);
  if (!ctx) return null;
  const { enquete, moi } = ctx;
  if (!peut(moi, "gerer_membres")) return <Interdit />;
  const { base, personnes, donnables, codes, fiches } = await lireEquipe(enqueteId, moi);
  const personne = personnes.find((p) => p.id === Number(membreId));
  const retour = (
    <Link href={`/enquetes/${enqueteId}/equipe`} className="inline-flex min-h-11 items-center underline">
      ← Toute l&apos;équipe
    </Link>
  );
  if (!personne) {
    return (
      <main className="space-y-4 px-3 py-5 tab:px-6">
        {retour}
        <p role="alert">Cette personne n&apos;est pas dans votre équipe.</p>
      </main>
    );
  }

  const lectureSeule = enquete.statut === "terminee";
  const soi = personne.id === moi.membre_id;
  const zonesGerees = peut(moi, "gerer_zones");
  const [zones, affectations] = zonesGerees
    ? await Promise.all([
        api<ZoneReglee[]>(`${base}/zones`),
        api<Affectation[]>(`${base}/affectations`),
      ])
    : [[], []];
  const champs = [
    ["Niveau", personne.niveau],
    ["Chef", personne.chef ?? "–"],
    ["Code agent", personne.code_agent ?? "Aucun"],
    ["Zone aujourd'hui", personne.zones.map((z) => z.nom).join(", ") || "Aucune"],
    ["Fiches", String(personne.fiches)],
  ];

  return (
    <main className="space-y-4 px-3 py-5 tab:px-6">
      {retour}
      <TitreDePage>{personne.username}</TitreDePage>
      <dl className="grid max-w-3xl grid-cols-2 border-2 border-encre">
        {champs.map(([nom, valeur]) => (
          <div key={nom} className="min-w-0 border-r border-b border-filet px-3 py-2">
            <dt className="text-[15px] text-second">{nom}</dt>
            <dd className="font-titre text-xl break-words">{valeur}</dd>
          </div>
        ))}
      </dl>

      {!lectureSeule && !soi ? (
        <div className="flex flex-wrap gap-3">
          <ActionEnDialogue
            bouton="Modifier"
            titre={`Modifier ${personne.username}`}
            valider="Enregistrer"
            action={modifierMembre.bind(null, enquete.id, personne.id)}
          >
            <ChampsMembre niveaux={donnables} personnes={personnes} codes={codes} membre={personne} />
            <AvisRecalcul fiches={fiches} si="Si son chef ou son code change" />
          </ActionEnDialogue>
          <ActionEnDialogue
            bouton="Retirer de l'enquête"
            variante="retrait"
            titre={`Retirer ${personne.username} ?`}
            valider="Oui, retirer"
            action={retirerMembre.bind(null, enquete.id, personne.id)}
          >
            <p>
              Cette personne n&apos;aura plus accès à l&apos;enquête. Ses fiches restent, et son code
              agent reste réservé.
            </p>
          </ActionEnDialogue>
        </div>
      ) : null}

      {zonesGerees ? (
        <section aria-labelledby="titre-zones" className="max-w-3xl space-y-3">
          <h2 id="titre-zones" className="text-[23px]">
            Ses zones
          </h2>
          <p className="text-[15px]">
            Sans zone à elle, une personne a celles de son chef. Pour changer de zone, donnez une
            date de fin à l&apos;ancienne.
          </p>
          <Affectations
            enqueteId={enquete.id}
            fiches={fiches}
            // Sa propre zone ne se change qu'au premier niveau.
            lectureSeule={lectureSeule || (soi && moi.niveau.position !== 1)}
            lignes={affectations
              .filter((a) => a.membre_id === personne.id)
              .map((a) => ({
                affectation: a,
                nom: zones.find((z) => z.id === a.zone_id)?.nom ?? "Zone",
              }))}
            choix={{
              libelle: "Zone",
              champ: "zone_id",
              fixe: { membre_id: personne.id },
              possibles: zones,
              bouton: "Affecter une zone",
              titre: `Affecter une zone à ${personne.username}`,
            }}
          />
          {zones.length === 0 ? <p>Aucune zone n&apos;existe encore : créez-en dans Réglages.</p> : null}
        </section>
      ) : null}
    </main>
  );
}
