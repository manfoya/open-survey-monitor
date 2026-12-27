"use client";

import { useState } from "react";

import { Champ, Selection } from "@/composants/ui";
import { nombreDeFiches } from "@/lib/format";
import type { CodesRecus, MembreEquipe, Niveau } from "@/lib/types";

/** Niveau, chef et code agent, à l'ajout comme à la modification. */
export function ChampsMembre({
  niveaux,
  personnes,
  codes,
  membre,
}: {
  /** Les niveaux qu'on peut donner : ceux placés sous le sien. */
  niveaux: Niveau[];
  /** Soi-même et les personnes placées sous soi, avec la position de leur niveau. */
  personnes: (MembreEquipe & { position: number; niveau: string })[];
  codes: CodesRecus;
  membre?: MembreEquipe;
}) {
  const [niveauId, setNiveauId] = useState(String(membre?.niveau_id ?? ""));
  const [choix, setChoix] = useState(membre?.code_agent ?? "");
  const [saisi, setSaisi] = useState("");
  const niveau = niveaux.find((n) => n.id === Number(niveauId));
  const chefs = personnes.filter((p) => niveau && p.position < niveau.position && p.id !== membre?.id);

  const actuel = membre?.code_agent ?? null;
  const libres = codes.valeurs.filter((c) => c.libre);
  const code = choix === "autre" ? saisi.trim() : choix;
  const fichesDe = (valeur: string) => codes.valeurs.find((c) => c.valeur === valeur)?.fiches ?? 0;
  const detenteur = personnes.find((p) => p.code_agent === code && p.id !== membre?.id);
  const reserve =
    code !== actuel &&
    (Boolean(detenteur) || codes.valeurs.some((c) => c.valeur === code && !c.libre));

  return (
    <>
      <Selection
        libelle="Niveau"
        name="niveau_id"
        required
        value={niveauId}
        onChange={(e) => setNiveauId(e.target.value)}
      >
        <option value="">Choisir un niveau</option>
        {niveaux.map((n) => (
          <option key={n.id} value={n.id}>
            {n.nom}
          </option>
        ))}
      </Selection>
      {niveau ? (
        <Selection
          key={niveau.id}
          libelle="Chef"
          name="chef_id"
          required
          defaultValue={chefs.some((c) => c.id === membre?.chef_id) ? String(membre?.chef_id) : ""}
        >
          <option value="" disabled>
            Choisir un chef
          </option>
          {chefs.map((c) => (
            <option key={c.id} value={c.id}>
              {c.username}, {c.niveau}
            </option>
          ))}
        </Selection>
      ) : null}
      {niveau?.droits.includes("collecter") ? (
        <>
          <Selection
            libelle="Code agent"
            name="code_choix"
            value={choix}
            onChange={(e) => setChoix(e.target.value)}
          >
            <option value="">Aucun</option>
            {actuel ? <option value={actuel}>{actuel} (code actuel)</option> : null}
            {libres.map((c) => (
              <option key={c.valeur} value={c.valeur}>
                {c.valeur}, libre ({nombreDeFiches(c.fiches)})
              </option>
            ))}
            <option value="autre">Saisir un autre code</option>
          </Selection>
          {choix === "autre" ? (
            <Champ
              libelle="Autre code agent"
              name="code_saisi"
              autoComplete="off"
              required
              value={saisi}
              onChange={(e) => setSaisi(e.target.value)}
              aide="Écrit exactement comme dans les fiches, zéros compris."
            />
          ) : null}
          <div role="status" className="space-y-2 empty:hidden">
            {reserve ? (
              <p className="border-2 border-invalide px-3 py-2 text-invalide">
                Ce code est réservé{detenteur ? ` à ${detenteur.username}` : ""}.
              </p>
            ) : null}
            {!reserve && code && code !== actuel && fichesDe(code) ? (
              <p className="border-2 border-encre bg-probleme px-3 py-2">
                Ce code a déjà {nombreDeFiches(fichesDe(code))} : elles seront rattachées à cette
                personne.
              </p>
            ) : null}
            {actuel && code !== actuel && fichesDe(actuel) ? (
              <p className="border-2 border-encre bg-probleme px-3 py-2">
                Le code {actuel} a déjà {nombreDeFiches(fichesDe(actuel))} : seul le responsable
                principal peut le changer.
              </p>
            ) : null}
          </div>
          {codes.coupee ? <p className="text-[15px]">Seuls les codes les plus fréquents sont proposés.</p> : null}
        </>
      ) : actuel ? (
        <input type="hidden" name="code_choix" value={actuel} />
      ) : null}
    </>
  );
}
