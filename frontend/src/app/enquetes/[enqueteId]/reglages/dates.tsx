"use client";

import { useState } from "react";

import { Bouton } from "@/composants/ui";
import { jourAnnee } from "@/lib/format";

/** Une liste de dates, envoyées dans « dates ». */
export function Dates({ initiales, lectureSeule }: { initiales: string[]; lectureSeule: boolean }) {
  const [dates, setDates] = useState(initiales);
  const [saisie, setSaisie] = useState("");

  // Un champ caché change pour que le formulaire sache qu'il a été modifié.
  const changer = (nouvelles: string[], bouton: HTMLElement) => {
    setDates(nouvelles);
    bouton.closest("form")?.dispatchEvent(new Event("input", { bubbles: true }));
  };

  return (
    <fieldset className="space-y-2">
      <legend className="font-bold">Dates précises</legend>
      <ul>
        {dates.map((d) => (
          <li key={d} className="flex flex-wrap items-center gap-3 py-1">
            <input type="hidden" name="dates" value={d} />
            <span>{jourAnnee(d)}</span>
            {lectureSeule ? null : (
              <Bouton
                variante="contour"
                aria-label={`Enlever le ${jourAnnee(d)}`}
                onClick={(e) => changer(dates.filter((x) => x !== d), e.currentTarget)}
              >
                Enlever
              </Bouton>
            )}
          </li>
        ))}
      </ul>
      {lectureSeule ? null : (
        <div className="flex flex-wrap items-end gap-3">
          <label className="block font-bold">
            Date à interdire
            <input
              type="date"
              value={saisie}
              onChange={(e) => setSaisie(e.target.value)}
              className="mt-1.5 block min-h-12 border-2 border-encre bg-white px-3 text-[17px] font-normal"
            />
          </label>
          <Bouton
            variante="contour"
            disabled={!saisie}
            onClick={(e) => {
              changer([...new Set([...dates, saisie])].sort(), e.currentTarget);
              setSaisie("");
            }}
          >
            Ajouter la date
          </Bouton>
        </div>
      )}
    </fieldset>
  );
}
