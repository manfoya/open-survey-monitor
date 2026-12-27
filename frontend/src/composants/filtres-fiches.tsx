import Form from "next/form";
import Link from "next/link";

import { ecrireFiltres, type Filtres } from "@/lib/filtres";
import type { AgentFiltrable } from "@/lib/types";

import { classesBouton, Champ, Selection } from "./ui";

/** Agent, équipe et dates. Le formulaire écrit les filtres dans l'adresse de la page. */
export function FiltresFiches({
  chemin,
  filtres,
  agents,
  sansAgent,
  children,
}: {
  chemin: string;
  filtres: Filtres;
  agents: AgentFiltrable[];
  /** Proposer les fiches sans agent : niveau 1 seulement. */
  sansAgent: boolean;
  /** Des champs propres à la page. */
  children?: React.ReactNode;
}) {
  return (
    <Form
      // Les champs reprennent l'adresse quand elle change.
      key={ecrireFiltres(filtres)}
      action={chemin}
      aria-label="Filtres des fiches"
      className="flex flex-wrap items-end gap-3"
    >
      {children}
      <Selection libelle="Agent" name="agent" defaultValue={filtres.agent ?? ""}>
        <option value="">Tous</option>
        {agents.map((a) => (
          <option key={a.membre_id} value={a.membre_id}>
            {a.agent}
            {a.retire ? " (retiré)" : ""}
          </option>
        ))}
        {sansAgent ? <option value="sans">Sans agent</option> : null}
      </Selection>
      {agents.some((a) => a.a_une_equipe) ? (
        <label className="flex min-h-12 items-center gap-2.5">
          <input
            type="checkbox"
            name="equipe"
            value="1"
            defaultChecked={filtres.equipe}
            className="h-[22px] w-[22px] accent-appli"
          />
          Avec son équipe
        </label>
      ) : null}
      <Champ libelle="Du" name="du" type="date" defaultValue={filtres.du} />
      <Champ libelle="Au" name="au" type="date" defaultValue={filtres.au} />
      <button type="submit" className={classesBouton("plein")}>
        Filtrer
      </button>
      {filtres.agent || filtres.du || filtres.au ? (
        <Link
          href={chemin + ecrireFiltres({ etat: filtres.etat })}
          className="flex min-h-12 items-center underline"
        >
          Effacer les filtres
        </Link>
      ) : null}
    </Form>
  );
}
