"use client";

import { useState } from "react";

import type { Resultat } from "@/composants/action-en-dialogue";
import { FormulaireReglage } from "@/composants/formulaire-reglage";
import { Bouton, Selection } from "@/composants/ui";
import type { Variable } from "@/lib/types";

/** La liste ordonnée des variables montrées en premier sur une fiche. */
export function Importantes({
  variables,
  initiales,
  lectureSeule,
  action,
}: {
  variables: Variable[];
  initiales: number[];
  lectureSeule: boolean;
  action: (donnees: FormData) => Promise<Resultat>;
}) {
  const [enregistrees, setEnregistrees] = useState(initiales);
  const [liste, setListe] = useState(() =>
    initiales.filter((id) => variables.some((v) => v.id === id)),
  );
  const nom = (id: number) => variables.find((v) => v.id === id)?.libelle ?? "";

  function deplacer(rang: number, pas: number) {
    const nouvelle = [...liste];
    [nouvelle[rang], nouvelle[rang + pas]] = [nouvelle[rang + pas], nouvelle[rang]];
    setListe(nouvelle);
  }

  return (
    <FormulaireReglage
      nom="Variables importantes"
      action={action}
      modifie={liste.join() !== enregistrees.join()}
      lectureSeule={lectureSeule}
      surEnregistre={() => setEnregistrees(liste)}
    >
      {liste.length === 0 ? <p>Aucune : aucune réponse n&apos;est affichée d&apos;office.</p> : null}
      <ol aria-label="Ordre des variables importantes">
        {liste.map((id, rang) => (
          <li key={id} aria-label={nom(id)} className="flex flex-wrap items-center gap-2 border-b border-filet py-1.5">
            <input type="hidden" name="variable" value={id} />
            <span className="min-w-0 flex-1 break-words">{nom(id)}</span>
            {lectureSeule ? null : (
              <>
                <Bouton variante="contour" disabled={rang === 0} onClick={() => deplacer(rang, -1)}>
                  Monter
                </Bouton>
                <Bouton variante="contour" disabled={rang === liste.length - 1} onClick={() => deplacer(rang, 1)}>
                  Descendre
                </Bouton>
                <Bouton variante="retrait" onClick={() => setListe(liste.filter((x) => x !== id))}>
                  Retirer
                </Bouton>
              </>
            )}
          </li>
        ))}
      </ol>
      {lectureSeule ? null : (
        <Selection
          libelle="Ajouter une variable"
          value=""
          onChange={(e) => e.target.value && setListe([...liste, Number(e.target.value)])}
        >
          <option value="">Choisir</option>
          {variables
            .filter((v) => !liste.includes(v.id))
            .map((v) => (
              <option key={v.id} value={v.id}>
                {v.libelle}
              </option>
            ))}
        </Selection>
      )}
    </FormulaireReglage>
  );
}
