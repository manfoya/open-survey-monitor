import { FormulaireReglage } from "@/composants/formulaire-reglage";
import { Champ } from "@/composants/ui";
import { api } from "@/lib/api";
import type { Regle, TypeRegle, Variable } from "@/lib/types";

import { reglerRegle } from "./actions";
import { Dates } from "./dates";
import { fichesRecalculees, type Partie } from "./partie";

const REGLES: Record<TypeRegle, { nom: string; aide: string }> = {
  duree_minimale: { nom: "Durée minimale", aide: "Un entretien trop court est invalide." },
  heures_travail: {
    nom: "Heures de travail",
    aide: "Le début et la fin doivent être le même jour, dans la plage.",
  },
  jours_interdits: {
    nom: "Jours interdits",
    aide: "Une fiche d'un jour interdit est invalide.",
  },
  gps: {
    nom: "Position dans la zone",
    aide: "La position reçue doit être dans la zone de l'agent ce jour-là.",
  },
  max_par_jour: {
    nom: "Maximum de fiches par jour",
    aide: "Les fiches en trop sont à évaluer.",
  },
  doublon: {
    nom: "Réponses en double",
    aide: "Une copie exacte d'une fiche déjà reçue est à évaluer.",
  },
};

const JOURS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"];

function Case({ libelle, ...reste }: React.ComponentProps<"input"> & { libelle: string }) {
  return (
    <label className="flex min-h-11 items-center gap-2.5">
      <input type="checkbox" className="h-[22px] w-[22px] flex-none accent-appli" {...reste} />
      {libelle}
    </label>
  );
}

function Parametres({
  regle,
  variables,
  lectureSeule,
}: {
  regle: Regle;
  variables: Variable[];
  lectureSeule: boolean;
}) {
  const p = regle.parametres;
  switch (regle.type) {
    case "duree_minimale":
      return (
        <Champ libelle="Durée minimale, en minutes" name="minutes" type="number" min={1} max={1440} defaultValue={p.minutes} />
      );
    case "max_par_jour":
      return (
        <Champ libelle="Nombre maximum par agent et par jour" name="maximum" type="number" min={1} max={100_000} defaultValue={p.maximum} />
      );
    case "heures_travail":
      return (
        <div className="grid grid-cols-2 gap-3">
          <Champ libelle="À partir de" name="debut" type="time" defaultValue={p.debut} />
          <Champ libelle="Jusqu'à" name="fin" type="time" defaultValue={p.fin} />
        </div>
      );
    case "jours_interdits":
      return (
        <>
          <fieldset>
            <legend className="font-bold">Chaque semaine</legend>
            <div className="flex flex-wrap gap-x-5">
              {JOURS.map((jour, i) => (
                <Case
                  key={jour}
                  libelle={jour}
                  name="jours_semaine"
                  value={i + 1}
                  defaultChecked={p.jours_semaine?.includes(i + 1)}
                />
              ))}
            </div>
          </fieldset>
          <Dates initiales={p.dates ?? []} lectureSeule={lectureSeule} />
        </>
      );
    case "doublon":
      return (
        <details>
          <summary className="min-h-11 cursor-pointer py-2 font-bold">
            Questions à ne pas comparer (identifiant ou heure technique)
          </summary>
          {variables.map((v) => (
            <Case
              key={v.id}
              libelle={v.libelle}
              name="ignorees"
              value={v.nom_source}
              defaultChecked={p.variables_ignorees?.includes(v.nom_source)}
            />
          ))}
          {variables.length === 0 ? <p>Aucune question connue.</p> : null}
        </details>
      );
    case "gps":
      return null;
  }
}

export async function Controles({ enquete, lectureSeule }: Partie) {
  const base = `/enquetes/${enquete.id}`;
  const [regles, variables, fiches] = await Promise.all([
    api<Regle[]>(`${base}/regles`),
    api<Variable[]>(`${base}/variables`),
    fichesRecalculees(enquete.id),
  ]);
  return (
    <div className="grid gap-5 pc:grid-cols-2">
      {regles.map((regle) => (
        <section
          key={regle.type}
          aria-label={REGLES[regle.type].nom}
          className="min-w-0 space-y-2 border-2 border-encre p-4"
        >
          <h2 className="text-[23px]">{REGLES[regle.type].nom}</h2>
          <p className="text-[15px]">{REGLES[regle.type].aide}</p>
          <FormulaireReglage
            nom={REGLES[regle.type].nom}
            action={reglerRegle.bind(null, enquete.id, regle.type)}
            recalcul={fiches}
            lectureSeule={lectureSeule}
          >
            <Case libelle="Contrôle activé" name="active" defaultChecked={regle.active} />
            <Parametres regle={regle} variables={variables} lectureSeule={lectureSeule} />
          </FormulaireReglage>
        </section>
      ))}
    </div>
  );
}
