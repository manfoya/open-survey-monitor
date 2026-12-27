import Link from "next/link";

import { ActionEnDialogue } from "@/composants/action-en-dialogue";
import { Affectations } from "@/composants/affectations";
import { Attente } from "@/composants/attente";
import { classesBouton } from "@/composants/ui";
import { api } from "@/lib/api";
import type { Affectation, MembreEquipe, ZoneReglee } from "@/lib/types";

import { creerZone, modifierZone, supprimerZone } from "./actions";
import { Editeur } from "./editeur";
import { fichesRecalculees, type Partie } from "./partie";

export async function Zones({ enquete, moi, adresse, lectureSeule }: Partie) {
  const base = `/enquetes/${enquete.id}`;
  const [zones, affectations, membres, fiches] = await Promise.all([
    api<ZoneReglee[]>(`${base}/zones`),
    api<Affectation[]>(`${base}/affectations`),
    api<Pick<MembreEquipe, "id" | "username">[]>(`${base}/membres`),
    fichesRecalculees(enquete.id),
  ]);
  const choisie = zones.find((z) => String(z.id) === adresse.zone);
  const nouvelle = adresse.zone === "nouvelle" && !lectureSeule;
  const chemin = "?partie=zones";

  return (
    <div className="grid gap-5 pc:grid-cols-[360px_minmax(0,1fr)]">
      <section aria-label="Liste des zones" className="min-w-0 space-y-3">
        {lectureSeule ? null : (
          <Link href={`${chemin}&zone=nouvelle#zone`} className={classesBouton("plein")}>
            Nouvelle zone
            <Attente />
          </Link>
        )}
        {zones.length === 0 ? <p>Aucune zone.</p> : null}
        <ul className="border-2 border-encre empty:hidden">
          {zones.map((z) => (
            <li key={z.id} className="border-b border-filet last:border-b-0">
              <Link
                href={`${chemin}&zone=${z.id}#zone`}
                aria-current={z.id === choisie?.id ? "true" : undefined}
                className={`flex min-h-14 flex-col justify-center px-3 py-1.5 ${
                  z.id === choisie?.id ? "bg-leger" : ""
                }`}
              >
                <strong className="break-words">{z.nom}</strong>
                <span className="text-[15px]">Rayon : {z.rayon_metres.toLocaleString("fr-FR")} m</span>
                <Attente />
              </Link>
            </li>
          ))}
        </ul>
      </section>

      <section id="zone" aria-label="Zone choisie" className="min-w-0 space-y-4">
        {choisie || nouvelle ? (
          <>
            <h2 className="text-[23px] break-words">{choisie?.nom ?? "Nouvelle zone"}</h2>
            {choisie && !choisie.modifiable && !lectureSeule ? (
              <p>Cette zone sert à des personnes qui ne sont pas placées sous vous : lecture seule.</p>
            ) : null}
            <Editeur
              key={choisie?.id ?? "nouvelle"}
              zones={zones}
              zone={choisie ?? null}
              // Une zone neuve ne sert à personne : rien n'est recalculé.
              fiches={choisie ? fiches : null}
              lectureSeule={lectureSeule || Boolean(choisie && !choisie.modifiable)}
              action={
                choisie
                  ? modifierZone.bind(null, enquete.id, choisie.id)
                  : creerZone.bind(null, enquete.id)
              }
            />
          </>
        ) : (
          <p>Choisissez une zone, ou créez-en une.</p>
        )}
        {choisie ? (
          <>
            <h3 className="text-xl">Personnes affectées</h3>
            <Affectations
              enqueteId={enquete.id}
              fiches={fiches}
              lectureSeule={lectureSeule}
              lignes={affectations
                .filter((a) => a.zone_id === choisie.id)
                .map((a) => ({
                  affectation: a,
                  nom: membres.find((m) => m.id === a.membre_id)?.username ?? "Personne retirée",
                }))}
              choix={{
                libelle: "Personne",
                champ: "membre_id",
                fixe: { zone_id: choisie.id },
                // Sa propre zone : au premier niveau seulement.
                possibles: membres
                  .filter((m) => m.id !== moi.membre_id || moi.niveau.position === 1)
                  .map((m) => ({ id: m.id, nom: m.username }))
                  .sort((a, b) => a.nom.localeCompare(b.nom, "fr")),
                bouton: "Affecter une personne",
                titre: `Affecter une personne à « ${choisie.nom} »`,
              }}
            />
            {!lectureSeule && choisie.modifiable && !choisie.utilisee ? (
              <ActionEnDialogue
                bouton="Supprimer la zone"
                variante="retrait"
                titre={`Supprimer « ${choisie.nom} » ?`}
                valider="Oui, supprimer"
                action={supprimerZone.bind(null, enquete.id, choisie.id)}
              >
                <p>Elle n&apos;a aucune affectation.</p>
              </ActionEnDialogue>
            ) : null}
          </>
        ) : null}
      </section>
    </div>
  );
}
