"use client";

import { useId, useState } from "react";

import type { Reponse } from "@/lib/types";

/** Le libellé, sinon la valeur brute, élément par élément. */
function ecrire(valeur: unknown, libelle: unknown, profondeur = 0): string {
  if (Array.isArray(valeur)) {
    const libelles = Array.isArray(libelle) ? libelle : [];
    return valeur
      .map((v, i) => ecrire(v, libelles[i], profondeur + 1))
      .join(profondeur === 0 ? "; " : ", ");
  }
  if (typeof libelle === "string") return libelle;
  return valeur === null || valeur === undefined ? "" : String(valeur);
}

const texteDe = (r: Reponse) => (r.valeur === null ? "" : ecrire(r.valeur, r.modalite));

function Liste({ reponses }: { reponses: Reponse[] }) {
  return (
    <dl>
      {reponses.map((r) => (
        <div key={r.nom} className="flex justify-between gap-4 py-1 leading-[26px]">
          <dt className="min-w-0 break-words">
            {r.libelle}
            {r.disparue ? " (n'est plus dans le questionnaire)" : ""}
          </dt>
          <dd className="min-w-0 text-right font-bold break-words">
            {texteDe(r) || <span className="font-normal text-second">Sans réponse</span>}
          </dd>
        </div>
      ))}
    </dl>
  );
}

const normal = (texte: string) =>
  texte.normalize("NFD").replace(/\p{Diacritic}/gu, "").toLocaleLowerCase("fr");

export function Reponses({ importantes, fiche }: { importantes: Reponse[]; fiche: Reponse[] }) {
  const [tout, setTout] = useState(false);
  const [recherche, setRecherche] = useState("");
  const id = useId();
  const cherche = normal(recherche.trim());
  const trouvees = fiche.filter((r) => normal(`${r.libelle} ${texteDe(r)}`).includes(cherche));

  return (
    <section>
      <h3 className="text-[21px] leading-[34px]">Réponses</h3>
      {!tout && importantes.length ? <Liste reponses={importantes} /> : null}
      <button
        type="button"
        aria-expanded={tout}
        aria-controls={id}
        onClick={() => setTout(!tout)}
        className="min-h-11 font-bold underline"
      >
        {tout ? "Masquer les réponses" : "Voir toutes les réponses"}
      </button>
      <div id={id} hidden={!tout} className="space-y-2">
        <label className="block font-bold">
          Chercher dans les réponses
          <input
            type="search"
            value={recherche}
            onChange={(e) => setRecherche(e.target.value)}
            className="mt-1.5 block min-h-12 w-full border-2 border-encre bg-white px-3 text-[17px] font-normal"
          />
        </label>
        {trouvees.length ? (
          <Liste reponses={trouvees} />
        ) : (
          <p role="status">{fiche.length ? "Aucune réponse trouvée." : "Fiche sans réponse."}</p>
        )}
      </div>
    </section>
  );
}
