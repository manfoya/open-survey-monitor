"use client";

import { useState } from "react";

import { Bouton, Champ, Selection } from "@/composants/ui";
import type { VariableDeQuota } from "@/lib/types";

// Dans cet ordre ; le second nom sert aux dates et aux heures.
const OPERATEURS: [string, string, string?][] = [
  ["equals", "est"],
  ["not_equals", "n'est pas"],
  ["in_list", "est l'une de ces réponses"],
  ["not_in_list", "n'est aucune de ces réponses"],
  ["greater_equal", "au moins", "à partir de"],
  ["less_equal", "au plus", "jusqu'à"],
  ["greater_than", "plus de", "après"],
  ["less_than", "moins de", "avant"],
  ["contains", "contient"],
  ["begins_with", "commence par"],
  ["ends_with", "finit par"],
  ["is_not_null", "a une réponse"],
  ["is_null", "n'a pas de réponse"],
];

type Regle = { cle: number; field: string; operator: string; value: string; values: string[] };

const vide = (cle: number): Regle => ({ cle, field: "", operator: "equals", value: "", values: [] });

const temporel = (type: string) => type === "date" || type === "heure";
const enListe = (operateur: string) => operateur === "in_list" || operateur === "not_in_list";

const SAISIES: Record<string, string> = { nombre: "number", date: "date", heure: "time" };

function Valeur({
  regle,
  variable,
  changer,
}: {
  regle: Regle;
  variable: VariableDeQuota;
  changer: (champs: Partial<Regle>) => void;
}) {
  if (regle.operator === "is_null" || regle.operator === "is_not_null") return null;
  if (variable.modalites.length && enListe(regle.operator)) {
    return (
      <fieldset>
        <legend className="font-bold">Réponses</legend>
        {variable.modalites.map((m) => (
          <label key={m.valeur} className="flex min-h-11 items-center gap-2.5">
            <input
              type="checkbox"
              className="h-[22px] w-[22px] accent-appli"
              checked={regle.values.includes(m.valeur)}
              onChange={(e) =>
                changer({
                  values: e.target.checked
                    ? [...regle.values, m.valeur]
                    : regle.values.filter((v) => v !== m.valeur),
                })
              }
            />
            {m.libelle}
          </label>
        ))}
      </fieldset>
    );
  }
  if (variable.modalites.length && (regle.operator === "equals" || regle.operator === "not_equals")) {
    return (
      <Selection
        libelle="Réponse"
        required
        value={regle.value}
        onChange={(e) => changer({ value: e.target.value })}
      >
        <option value="">Choisir une réponse</option>
        {variable.modalites.map((m) => (
          <option key={m.valeur} value={m.valeur}>
            {m.libelle}
          </option>
        ))}
      </Selection>
    );
  }
  const liste = enListe(regle.operator);
  return (
    <Champ
      libelle="Valeur"
      type={liste ? "text" : (SAISIES[variable.type] ?? "text")}
      step={variable.type === "nombre" ? "any" : undefined}
      required
      value={regle.value}
      onChange={(e) => changer({ value: e.target.value })}
      aide={liste ? "Plusieurs valeurs séparées par des virgules." : undefined}
    />
  );
}

/** La condition d'un quota, sans écrire de code. Elle part dans le champ « definition ». */
export function Condition({ variables }: { variables: VariableDeQuota[] }) {
  const [regles, setRegles] = useState<Regle[]>([vide(0)]);
  const [liaison, setLiaison] = useState("and");

  const changer = (cle: number, champs: Partial<Regle>) =>
    setRegles((toutes) => toutes.map((r) => (r.cle === cle ? { ...r, ...champs } : r)));
  const definition = {
    combinator: liaison,
    rules: regles.map((r) => ({
      field: r.field,
      operator: r.operator,
      value: r.operator.startsWith("is_")
        ? undefined
        : enListe(r.operator) && r.values.length
          ? r.values
          : r.value,
    })),
  };

  return (
    <div className="space-y-3">
      <input type="hidden" name="definition" value={JSON.stringify(definition)} />
      {regles.length > 1 ? (
        <Selection libelle="La fiche compte si" value={liaison} onChange={(e) => setLiaison(e.target.value)}>
          <option value="and">toutes les conditions sont vraies</option>
          <option value="or">au moins une condition est vraie</option>
        </Selection>
      ) : null}
      {regles.map((r, rang) => {
        const variable = variables.find((v) => v.nom_source === r.field);
        return (
          <fieldset key={r.cle} className="space-y-3 border-2 border-filet p-3">
            <legend className="px-1 font-bold">Condition {rang + 1}</legend>
            <Selection
              libelle="Question"
              required
              value={r.field}
              onChange={(e) => changer(r.cle, { ...vide(r.cle), field: e.target.value })}
            >
              <option value="">Choisir une question</option>
              {variables.map((v) => (
                <option key={v.nom_source} value={v.nom_source}>
                  {v.libelle}
                </option>
              ))}
            </Selection>
            {variable ? (
              <>
                <Selection
                  libelle="Comparaison"
                  value={r.operator}
                  onChange={(e) => changer(r.cle, { operator: e.target.value, value: "", values: [] })}
                >
                  {OPERATEURS.filter(([o]) => variable.operateurs.includes(o)).map(
                    ([o, nom, date]) => (
                      <option key={o} value={o}>
                        {temporel(variable.type) && date ? date : nom}
                      </option>
                    ),
                  )}
                </Selection>
                <Valeur regle={r} variable={variable} changer={(c) => changer(r.cle, c)} />
              </>
            ) : null}
            {regles.length > 1 ? (
              <Bouton
                variante="retrait"
                onClick={() => setRegles(regles.filter((autre) => autre.cle !== r.cle))}
              >
                Enlever la condition {rang + 1}
              </Bouton>
            ) : null}
          </fieldset>
        );
      })}
      <Bouton
        variante="contour"
        onClick={() => setRegles([...regles, vide(Math.max(...regles.map((r) => r.cle)) + 1)])}
      >
        Ajouter une condition
      </Bouton>
    </div>
  );
}
