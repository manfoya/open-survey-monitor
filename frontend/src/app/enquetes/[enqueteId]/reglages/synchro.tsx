import { ActionEnDialogue } from "@/composants/action-en-dialogue";
import { FormulaireReglage } from "@/composants/formulaire-reglage";
import { Synchros } from "@/composants/synchros";
import { Selection } from "@/composants/ui";
import { api } from "@/lib/api";
import type { Synchro as Ligne } from "@/lib/types";

import { lancerSynchro, planifierSynchro } from "./actions";
import type { Partie } from "./partie";
import { Suivre } from "./suivre";

const INTERVALLES: [number, string][] = [
  [15, "Toutes les 15 minutes"],
  [30, "Toutes les 30 minutes"],
  [60, "Toutes les heures"],
  [180, "Toutes les 3 heures"],
  [360, "Toutes les 6 heures"],
  [1440, "Une fois par jour"],
];

export async function Synchro({ enquete }: Partie) {
  const synchros = await api<Ligne[]>(`/enquetes/${enquete.id}/synchros`);
  const derniere = synchros[0];
  const active = enquete.statut === "active";
  const enCours = derniere?.etat === "en_attente" || derniere?.etat === "en_cours";
  const refusees = derniere?.etat === "echec" ? derniere.suppressions_refusees : null;
  const actuel = enquete.synchro_intervalle_minutes;

  return (
    <div className="max-w-2xl space-y-5">
      {active ? (
        <div className="flex flex-wrap items-start gap-3">
          {enCours ? (
            <p role="status" className="font-bold">
              Synchro demandée, en cours de traitement…
            </p>
          ) : (
            <ActionEnDialogue
              bouton="Lancer la synchro"
              variante="plein"
              titre="Lancer la synchro ?"
              valider="Lancer"
              action={lancerSynchro.bind(null, enquete.id, null)}
            >
              <p>Les fiches sont relues à la source, et leurs contrôles recalculés.</p>
            </ActionEnDialogue>
          )}
          {refusees ? (
            <ActionEnDialogue
              bouton={`Accepter ${refusees} suppressions`}
              variante="retrait"
              titre={`Accepter ${refusees} suppressions ?`}
              valider="Oui, accepter et relancer"
              action={lancerSynchro.bind(null, enquete.id, refusees)}
            >
              <p>
                La dernière synchro a été arrêtée : {refusees} fiches ne sont plus dans la source.
                Elles seront marquées supprimées. Vérifiez la source avant de confirmer.
              </p>
            </ActionEnDialogue>
          ) : null}
        </div>
      ) : (
        <p>Seule une enquête active est synchronisée.</p>
      )}
      {enCours ? <Suivre /> : null}

      <section className="space-y-2">
        <h2 className="text-[23px]">Synchro automatique</h2>
        <FormulaireReglage
          nom="Synchro automatique"
          action={planifierSynchro.bind(null, enquete.id)}
          lectureSeule={enquete.statut === "terminee"}
        >
          <Selection libelle="Fréquence" name="intervalle" defaultValue={actuel ?? ""}>
            <option value="">Désactivée</option>
            {actuel && !INTERVALLES.some(([m]) => m === actuel) ? (
              <option value={actuel}>Toutes les {actuel} minutes</option>
            ) : null}
            {INTERVALLES.map(([minutes, nom]) => (
              <option key={minutes} value={minutes}>
                {nom}
              </option>
            ))}
          </Selection>
        </FormulaireReglage>
      </section>

      <Synchros synchros={synchros} fuseau={enquete.fuseau_horaire} avecFiches />
    </div>
  );
}
