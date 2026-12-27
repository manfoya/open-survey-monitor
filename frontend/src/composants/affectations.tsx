import { ActionEnDialogue } from "@/composants/action-en-dialogue";
import { jourAnnee } from "@/lib/format";
import type { Affectation } from "@/lib/types";

import { activerAffectation, affecter, changerDates } from "./affectations-actions";
import { AvisRecalcul } from "./avis-recalcul";
import { Champ, Selection } from "./ui";

export function periode({ date_debut, date_fin }: Affectation) {
  if (date_debut && date_fin) return `du ${jourAnnee(date_debut)} au ${jourAnnee(date_fin)}`;
  if (date_debut) return `à partir du ${jourAnnee(date_debut)}`;
  return date_fin ? `jusqu'au ${jourAnnee(date_fin)}` : "sans dates";
}

function Dates({ affectation }: { affectation?: Affectation }) {
  return (
    <>
      <Champ libelle="Du (facultatif)" name="date_debut" type="date" defaultValue={affectation?.date_debut ?? ""} />
      <Champ libelle="Au (facultatif)" name="date_fin" type="date" defaultValue={affectation?.date_fin ?? ""} />
    </>
  );
}

/**
 * Les zones d'une personne, ou les personnes d'une zone : la liste, et ce qu'on peut y
 * faire avec le droit de gérer les zones.
 */
export function Affectations({
  enqueteId,
  lignes,
  choix,
  fiches,
  lectureSeule,
}: {
  enqueteId: number;
  lignes: { affectation: Affectation; nom: string }[];
  /** Ce qu'on peut ajouter : des zones à une personne, ou des personnes à une zone. */
  choix: {
    libelle: string;
    champ: "zone_id" | "membre_id";
    fixe: Record<string, number>;
    possibles: { id: number; nom: string }[];
    bouton: string;
    titre: string;
  };
  fiches: number;
  lectureSeule: boolean;
}) {
  return (
    <div className="space-y-3">
      {lignes.length === 0 ? (
        <p>Aucune affectation.</p>
      ) : (
        <ul className="border-2 border-encre bg-white">
          {lignes.map(({ affectation: a, nom }) => (
            <li
              key={a.id}
              aria-label={nom}
              className="flex flex-wrap items-center justify-between gap-2 border-b border-filet px-3 py-2 last:border-b-0"
            >
              <p className="min-w-0 break-words">
                <strong>{nom}</strong>, {periode(a)}
                {a.est_active ? "" : " (annulée pour toutes les dates)"}
              </p>
              {lectureSeule ? null : (
                <div className="flex flex-wrap gap-2">
                  <ActionEnDialogue
                    bouton="Changer les dates"
                    titre={`Dates de « ${nom} »`}
                    valider="Enregistrer"
                    action={changerDates.bind(null, enqueteId, a.id)}
                  >
                    <Dates affectation={a} />
                    <AvisRecalcul fiches={fiches} />
                  </ActionEnDialogue>
                  <ActionEnDialogue
                    bouton={a.est_active ? "Annuler l'affectation" : "Rétablir"}
                    variante={a.est_active ? "retrait" : "contour"}
                    titre={a.est_active ? `Annuler « ${nom} » ?` : `Rétablir « ${nom} » ?`}
                    valider={a.est_active ? "Oui, annuler" : "Rétablir"}
                    action={activerAffectation.bind(null, enqueteId, a.id, !a.est_active)}
                  >
                    {a.est_active ? (
                      <p>
                        Elle ne comptera plus pour aucune date. Pour l&apos;arrêter sans toucher au
                        passé, changez plutôt sa date de fin.
                      </p>
                    ) : null}
                    <AvisRecalcul fiches={fiches} />
                  </ActionEnDialogue>
                </div>
              )}
            </li>
          ))}
        </ul>
      )}
      {!lectureSeule && choix.possibles.length ? (
        <ActionEnDialogue
          bouton={choix.bouton}
          titre={choix.titre}
          valider="Affecter"
          action={affecter.bind(null, enqueteId)}
        >
          {Object.entries(choix.fixe).map(([nom, valeur]) => (
            <input key={nom} type="hidden" name={nom} value={valeur} />
          ))}
          <Selection libelle={choix.libelle} name={choix.champ} required defaultValue="">
            <option value="" disabled>
              Choisir
            </option>
            {choix.possibles.map((p) => (
              <option key={p.id} value={p.id}>
                {p.nom}
              </option>
            ))}
          </Selection>
          <Dates />
          <AvisRecalcul fiches={fiches} />
        </ActionEnDialogue>
      ) : null}
    </div>
  );
}
