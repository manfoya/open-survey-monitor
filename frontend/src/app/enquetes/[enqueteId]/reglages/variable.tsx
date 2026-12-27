"use client";

import { useState } from "react";

import type { Resultat } from "@/composants/action-en-dialogue";
import { FormulaireReglage } from "@/composants/formulaire-reglage";
import { Bouton, Champ, Selection } from "@/composants/ui";
import { nombreDeFiches } from "@/lib/format";
import type { ValeursRecues, Variable } from "@/lib/types";

const STATUTS = ["complet", "partiel", "refus"];
const AVEC_FORMAT = ["date", "debut", "fin"];

export function FormulaireVariable({
  variable,
  fonctions,
  prises,
  recues,
  fiches,
  lectureSeule,
  action,
}: {
  variable: Variable;
  fonctions: Record<string, string>;
  /** Les fonctions portées par une autre variable. */
  prises: string[];
  /** Les valeurs reçues, quand la variable porte déjà la fonction statut. */
  recues: ValeursRecues | null;
  fiches: number;
  lectureSeule: boolean;
  action: (donnees: FormData) => Promise<Resultat>;
}) {
  const declares = new Map(
    Object.entries(variable.valeurs_statut ?? {}).flatMap(([statut, valeurs]) =>
      valeurs.map((v) => [v, statut] as const),
    ),
  );
  const [fonction, setFonction] = useState(variable.fonction ?? "");
  const [format, setFormat] = useState(variable.format_date ?? "");
  const [statutsChanges, setStatutsChanges] = useState(false);
  const [ajoutees, setAjoutees] = useState<number[]>([]);

  const avecFormat = AVEC_FORMAT.includes(fonction) || ["date", "heure"].includes(variable.type);
  const recalcule =
    fonction !== (variable.fonction ?? "") ||
    (avecFormat && format !== (variable.format_date ?? "")) ||
    statutsChanges;
  const connues = [
    ...new Set([...(recues?.valeurs.map((v) => v.valeur) ?? []), ...declares.keys()]),
  ];

  const choixStatut = (nom: string, initial: string) => (
    <Selection
      libelle={nom}
      name="statut"
      defaultValue={initial}
      onChange={() => setStatutsChanges(true)}
    >
      <option value="">Non déclarée</option>
      {STATUTS.map((s) => (
        <option key={s} value={s}>
          {s === "complet" ? "Complet" : s === "partiel" ? "Partielle" : "Refus"}
        </option>
      ))}
    </Selection>
  );

  return (
    <FormulaireReglage
      nom="Réglage de la variable"
      action={action}
      recalcul={recalcule ? fiches : null}
      lectureSeule={lectureSeule}
      surEnregistre={() => {
        setStatutsChanges(false);
        setAjoutees([]);
      }}
    >
      <Champ libelle="Libellé" name="libelle" defaultValue={variable.libelle} required />
      <Selection
        libelle="Fonction"
        name="fonction"
        value={fonction}
        onChange={(e) => setFonction(e.target.value)}
        disabled={variable.repetee}
      >
        <option value="">Aucune</option>
        {Object.entries(fonctions).map(([cle, nom]) => (
          <option key={cle} value={cle} disabled={prises.includes(cle)}>
            {nom}
            {prises.includes(cle) ? " (déjà prise)" : ""}
          </option>
        ))}
      </Selection>
      {variable.repetee ? (
        <p className="text-[15px]">Question répétée : elle ne peut pas avoir de fonction.</p>
      ) : null}
      {avecFormat ? (
        <Champ
          libelle="Format de la date ou de l'heure"
          name="format_date"
          value={format}
          onChange={(e) => setFormat(e.target.value)}
          list="formats"
          aide="Vide : reconnu seul (2026-03-31, 20260331). Exemples : %d/%m/%Y, HHMM, HHMMSS, unix."
        />
      ) : null}
      <datalist id="formats">
        {["%d/%m/%Y", "%Y%m%d", "HHMM", "HHMMSS", "unix"].map((f) => (
          <option key={f} value={f} />
        ))}
      </datalist>

      {fonction === "statut" && !recues ? (
        <p>Enregistrez d&apos;abord la fonction : les valeurs reçues seront alors proposées.</p>
      ) : null}
      {fonction === "statut" && recues ? (
        <fieldset className="space-y-3 border-2 border-filet p-3">
          <legend className="px-1 font-bold">Ce que veulent dire les valeurs</legend>
          <input type="hidden" name="statuts" value="1" />
          {connues.map((valeur) => {
            const nombre = recues.valeurs.find((v) => v.valeur === valeur)?.fiches ?? 0;
            return (
              <div key={valeur}>
                <input type="hidden" name="valeur" value={valeur} />
                {choixStatut(`Valeur « ${valeur} » (${nombreDeFiches(nombre)})`, declares.get(valeur) ?? "")}
              </div>
            );
          })}
          {ajoutees.map((cle, i) => (
            <div key={cle} className="space-y-2 border-t border-filet pt-2">
              <Champ libelle={`Autre valeur ${i + 1}`} name="valeur" required />
              {choixStatut(`Sens de l'autre valeur ${i + 1}`, "complet")}
            </div>
          ))}
          {lectureSeule ? null : (
            <Bouton
              variante="contour"
              onClick={() => {
                setStatutsChanges(true);
                setAjoutees([...ajoutees, Date.now()]);
              }}
            >
              Ajouter une valeur pas encore reçue
            </Bouton>
          )}
          {recues.coupee ? <p className="text-[15px]">Seules les valeurs les plus fréquentes sont proposées.</p> : null}
        </fieldset>
      ) : null}
    </FormulaireReglage>
  );
}
