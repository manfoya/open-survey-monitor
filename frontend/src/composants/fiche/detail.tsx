import Link from "next/link";

import { Alerte } from "@/composants/ui";
import {
  etatDe,
  heure,
  jourDeLaFiche,
  jourLong,
  momentLong,
  NOMS_ETATS,
  numero,
} from "@/lib/format";
import type { FicheComplete } from "@/lib/types";

import { Decisions } from "./decisions";
import { Reponses } from "./reponses";

function Tampon({ fiche }: { fiche: FicheComplete }) {
  const derniere = fiche.decisions.at(-1);
  const etat = etatDe(fiche);
  const mot =
    derniere?.decision === "rejetee" && etat === "invalide"
      ? "Rejetée"
      : derniere?.decision === "validee" && etat === "valide"
        ? "Validée"
        : NOMS_ETATS[etat];
  const couleur =
    etat === "valide" ? "text-valide" : etat === "invalide" ? "text-invalide" : "text-encre";
  return (
    <p
      className={`-rotate-5 border-4 border-double border-current bg-white px-4 py-1 font-titre text-2xl font-bold ${couleur}`}
    >
      <span className="sr-only">État : </span>
      {mot}
    </p>
  );
}

/** Une fiche : ses problèmes, ses réponses et l'historique des décisions. */
export function DetailFiche({
  enqueteId,
  fiche,
  fuseau,
  ici,
  suivante,
  surLaCarte,
}: {
  enqueteId: string;
  fiche: FicheComplete;
  fuseau: string;
  /** L'adresse qui montre cette fiche, gardée si la décision est refusée. */
  ici: string;
  /** Où aller après une décision ; sans elle, on reste sur la fiche. */
  suivante?: string;
  /** La fiche est déjà montrée sur la carte. */
  surLaCarte?: boolean;
}) {
  const jour = jourDeLaFiche(fiche, fuseau);
  const duree =
    fiche.debut && fiche.fin && fiche.fin >= fiche.debut
      ? Math.floor((Date.parse(fiche.fin) - Date.parse(fiche.debut)) / 60_000)
      : null;
  const champs = [
    ["Agent", fiche.agent ?? "Sans agent"],
    ["Code", fiche.code_agent ?? "Aucun"],
    ["Jour", jour ? jourLong(jour) : "Inconnu"],
    ["Durée", duree === null ? "Inconnue" : `${duree} min`],
    ["Début", fiche.debut ? heure(fiche.debut, fuseau) : "Absent"],
    ["Fin", fiche.fin ? heure(fiche.fin, fuseau) : "Absente"],
    ["Zone", fiche.zones.map((z) => z.nom).join(", ") || "Aucune"],
    ["Identifiant à la source", fiche.id_source],
  ];

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <h2 className="flex items-center gap-3 text-2xl">
          <span className="bg-white">Fiche</span>
          <span className="flex bg-white" aria-hidden="true">
            {[...numero(fiche.id)].map((chiffre, i) => (
              <span
                key={i}
                className="-mr-0.5 grid h-12 w-9 place-items-center border-2 border-encre text-3xl"
              >
                {chiffre}
              </span>
            ))}
          </span>
          <span className="sr-only">{numero(fiche.id)}</span>
        </h2>
        <Tampon fiche={fiche} />
      </div>

      {fiche.supprimee_le ? (
        <Alerte genre="info">
          Supprimée de la source le {momentLong(fiche.supprimee_le, fuseau)}.
        </Alerte>
      ) : null}
      {fiche.reponses_changees_depuis_rejet ? (
        <Alerte genre="info">Les réponses ont changé depuis le rejet.</Alerte>
      ) : null}

      {fiche.problemes?.length ? (
        <ul aria-label="Problèmes" className="space-y-2 bg-probleme px-4 py-3">
          {fiche.problemes.map((p, i) => (
            <li key={i}>
              <strong className="block text-xl">{p.titre}</strong>
              {p.detail}
            </li>
          ))}
        </ul>
      ) : null}

      <dl className="grid grid-cols-2 border-2 border-encre bg-white">
        {champs.map(([nom, valeur]) => (
          <div key={nom} className="min-w-0 border-r border-b border-filet px-3 py-2">
            <dt className="text-[15px] text-second">{nom}</dt>
            <dd className="font-titre text-xl break-words">{valeur}</dd>
          </div>
        ))}
      </dl>

      {fiche.position ? (
        <p className="bg-white">
          {fiche.position.texte}{" "}
          {fiche.position.sur_la_carte && !surLaCarte ? (
            <Link href={`/enquetes/${enqueteId}/carte?fiche=${fiche.id}`} className="underline">
              Voir sur la Carte
            </Link>
          ) : null}
        </p>
      ) : null}

      <Reponses key={`reponses-${fiche.id}`} importantes={fiche.importantes} fiche={fiche.fiche} />

      <section>
        <h3 className="text-[21px] leading-[34px]">Historique des décisions</h3>
        {fiche.decisions.length === 0 ? (
          <p>Aucune décision.</p>
        ) : (
          <ol className="border-2 border-encre bg-white">
            {[...fiche.decisions].reverse().map((d) => (
              <li key={d.id} className="border-b border-filet px-3 py-2 last:border-b-0">
                <p>
                  <strong className={d.decision === "validee" ? "text-valide" : "text-invalide"}>
                    {d.decision === "validee" ? "Validée" : "Rejetée"}
                  </strong>{" "}
                  par {d.username}, le {momentLong(d.decide_le, fuseau)}
                </p>
                {d.motif ? <p className="break-words">Motif : {d.motif}</p> : null}
                {d.decision === "validee" && d.libelles?.length ? (
                  <p className="text-[15px]">Problèmes acceptés : {d.libelles.join(", ")}.</p>
                ) : null}
              </li>
            ))}
          </ol>
        )}
      </section>

      <Decisions
        key={`decisions-${fiche.id}`}
        enqueteId={Number(enqueteId)}
        ficheId={fiche.id}
        version={fiche.version}
        actions={fiche.actions}
        ici={ici}
        suivante={suivante}
      />
    </div>
  );
}
