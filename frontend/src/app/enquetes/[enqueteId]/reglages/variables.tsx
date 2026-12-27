import Link from "next/link";

import { Attente } from "@/composants/attente";
import { api } from "@/lib/api";
import type { ValeursRecues, Variable } from "@/lib/types";

import { choisirImportantes, reglerVariable } from "./actions";
import { Importantes } from "./importantes";
import { Importer } from "./importer";
import { fichesRecalculees, type Partie } from "./partie";
import { FormulaireVariable } from "./variable";

const FONCTIONS: Record<string, string> = {
  date: "Date de l'entretien",
  debut: "Début de l'entretien",
  fin: "Fin de l'entretien",
  latitude: "Latitude",
  longitude: "Longitude",
  agent: "Code de l'agent",
  statut: "Statut de la fiche",
};

export async function Variables({ enquete, lectureSeule, adresse }: Partie) {
  const base = `/enquetes/${enquete.id}`;
  const [variables, importantes, recues, fiches] = await Promise.all([
    api<Variable[]>(`${base}/variables`),
    api<Variable[]>(`${base}/variables-importantes`),
    api<ValeursRecues>(`${base}/valeurs-recues/statut`),
    fichesRecalculees(enquete.id),
  ]);
  const choisie = variables.find((v) => String(v.id) === adresse.variable);

  return (
    <div className="space-y-5">
      {lectureSeule ? null : <Importer enqueteId={enquete.id} />}
      {variables.length === 0 ? (
        <p>Aucune variable : importez-les depuis la source.</p>
      ) : (
        <>
          <section aria-labelledby="titre-importantes" className="max-w-2xl space-y-2">
            <h2 id="titre-importantes" className="text-[23px]">
              Variables importantes
            </h2>
            <p className="text-[15px]">Affichées en haut d&apos;une fiche, dans cet ordre.</p>
            <Importantes
              variables={variables.filter((v) => !v.absente_de_la_source)}
              initiales={importantes.map((v) => v.id)}
              lectureSeule={lectureSeule}
              action={choisirImportantes.bind(null, enquete.id)}
            />
          </section>

          <div className="grid gap-5 pc:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
            <section aria-labelledby="titre-variables" className="min-w-0 space-y-2">
              <h2 id="titre-variables" className="text-[23px]">
                Toutes les variables
              </h2>
              <ul aria-label="Liste des variables" className="max-h-[60vh] overflow-y-auto border-2 border-encre">
                {variables.map((v) => (
                  <li key={v.id} className="border-b border-filet last:border-b-0">
                    <Link
                      href={`?partie=variables&variable=${v.id}#variable`}
                      aria-current={v.id === choisie?.id ? "true" : undefined}
                      className={`flex min-h-14 flex-wrap items-center justify-between gap-x-3 px-3 py-1.5 ${
                        v.id === choisie?.id ? "bg-leger" : ""
                      }`}
                    >
                      <span className="min-w-0 break-words">
                        <strong>{v.libelle}</strong>
                        <span className="block text-[15px] text-second">
                          {v.nom_source}
                          {v.absente_de_la_source ? ", disparue de la source" : ""}
                        </span>
                      </span>
                      <span className="text-[15px]">{v.fonction ? FONCTIONS[v.fonction] : ""}</span>
                      <Attente />
                    </Link>
                  </li>
                ))}
              </ul>
            </section>
            <section id="variable" aria-label="Variable choisie" className="min-w-0 space-y-3">
              {choisie ? (
                <>
                  <h2 className="text-[23px] break-words">{choisie.libelle}</h2>
                  <FormulaireVariable
                    key={choisie.id}
                    variable={choisie}
                    fonctions={FONCTIONS}
                    prises={variables
                      .filter((v) => v.fonction && v.id !== choisie.id)
                      .map((v) => v.fonction!)}
                    recues={choisie.fonction === "statut" ? recues : null}
                    fiches={fiches}
                    lectureSeule={lectureSeule}
                    action={reglerVariable.bind(null, enquete.id, choisie.id)}
                  />
                </>
              ) : (
                <p>Choisissez une variable dans la liste pour la régler.</p>
              )}
            </section>
          </div>
        </>
      )}
    </div>
  );
}
