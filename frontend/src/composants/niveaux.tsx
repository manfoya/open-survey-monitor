"use client";

import { useState, useTransition } from "react";

import type { Droit, Niveau } from "@/lib/types";

import { ActionEnDialogue, type Resultat } from "./action-en-dialogue";
import { Alerte, Champ } from "./ui";

const DROITS: { droit: Droit; nom: string }[] = [
  { droit: "collecter", nom: "Collecter des fiches" },
  { droit: "voir_details_controles", nom: "Voir le détail des contrôles" },
  { droit: "evaluer_soumissions", nom: "Évaluer les fiches" },
  { droit: "valider_invalides", nom: "Valider une fiche invalide" },
  { droit: "rejeter_valides", nom: "Rejeter une fiche valide" },
  { droit: "gerer_membres", nom: "Gérer les membres" },
  { droit: "gerer_quotas", nom: "Gérer les quotas" },
  { droit: "gerer_zones", nom: "Gérer les zones" },
  { droit: "gerer_regles", nom: "Gérer les règles et variables" },
  { droit: "envoyer_messages", nom: "Envoyer des messages" },
];

function Case({
  nom,
  cochee,
  bloquee,
  surClic,
}: {
  nom: string;
  cochee: boolean;
  bloquee: boolean;
  surClic?: () => void;
}) {
  return (
    <button
      type="button"
      role="checkbox"
      aria-checked={cochee}
      disabled={bloquee}
      onClick={surClic}
      className="flex min-h-12 items-center gap-3 border-b border-filet px-3.5 py-1.5 text-left disabled:text-second"
    >
      <span
        aria-hidden="true"
        className={`grid h-6 w-6 flex-none place-items-center border-2 border-encre font-bold text-white ${
          cochee ? "bg-appli" : "bg-white"
        }`}
      >
        {cochee ? "✓" : ""}
      </span>
      {nom}
    </button>
  );
}

/** Les niveaux et leurs droits, au portail admin comme dans les réglages. */
export function Niveaux({
  niveaux,
  lectureSeule,
  exportModifiable = false,
  ajouter,
  regler: enregistrer,
  renommer,
  supprimer,
}: {
  niveaux: Niveau[];
  lectureSeule: boolean;
  /** Seul le responsable principal accorde le droit d'exporter. */
  exportModifiable?: boolean;
  ajouter: (donnees: FormData) => Promise<Resultat>;
  regler: (
    niveauId: number,
    changements: { droits?: Droit[]; multi_enquetes?: boolean },
  ) => Promise<Resultat>;
  renommer: (niveauId: number, donnees: FormData) => Promise<Resultat>;
  supprimer: (niveauId: number) => Promise<Resultat>;
}) {
  const [choisiId, setChoisiId] = useState(niveaux[0]?.id);
  const [erreur, setErreur] = useState("");
  const [enCours, demarrer] = useTransition();
  const niveau = niveaux.find((n) => n.id === choisiId) ?? niveaux[0];
  if (!niveau) return null;

  const premier = niveau.position === 1;
  const fige = lectureSeule || enCours;

  function regler(changements: { droits?: Droit[]; multi_enquetes?: boolean }) {
    setErreur("");
    demarrer(async () => {
      const resultat = await enregistrer(niveau.id, changements);
      if (resultat.erreur) setErreur(resultat.erreur);
    });
  }

  // Au portail admin, le droit d'export est renvoyé tel quel.
  const basculer = (droit: Droit) =>
    regler({
      droits: niveau.droits.includes(droit)
        ? niveau.droits.filter((d) => d !== droit)
        : [...niveau.droits, droit],
    });

  return (
    <section aria-labelledby="titre-niveaux">
      <div className="mb-2.5 flex flex-wrap items-center justify-between gap-3">
        <h3 id="titre-niveaux" className="text-[23px]">
          Niveaux et droits
        </h3>
        {!lectureSeule && niveaux.length < 5 ? (
          <ActionEnDialogue
            bouton="Ajouter un niveau"
            titre="Ajouter un niveau"
            valider="Ajouter"
            action={ajouter}
          >
            <Champ libelle="Nom du niveau" name="nom" required />
            <p className="text-[15px]">Il est placé sous les autres, sans aucun droit.</p>
          </ActionEnDialogue>
        ) : null}
      </div>

      <div className="flex flex-wrap gap-y-1.5">
        {niveaux.map((n) => (
          <button
            key={n.id}
            type="button"
            aria-pressed={n.id === niveau.id}
            onClick={() => {
              setChoisiId(n.id);
              setErreur("");
            }}
            className={`-mr-0.5 min-h-11 border-2 border-encre px-3.5 font-bold ${
              n.id === niveau.id ? "bg-encre text-white" : "bg-white"
            }`}
          >
            {n.nom}
          </button>
        ))}
      </div>

      {erreur ? (
        <div className="mt-3">
          <Alerte>{erreur}</Alerte>
        </div>
      ) : null}

      <div
        role="group"
        aria-label={`Droits du niveau ${niveau.nom}`}
        className="mt-3.5 grid border-2 border-encre tab:grid-cols-2"
      >
        {DROITS.map(({ droit, nom }) => (
          <Case
            key={droit}
            nom={nom}
            cochee={premier || niveau.droits.includes(droit)}
            bloquee={premier || fige}
            surClic={() => basculer(droit)}
          />
        ))}
        <Case
          nom="Participer à plusieurs enquêtes"
          cochee={niveau.multi_enquetes}
          bloquee={fige}
          surClic={() => regler({ multi_enquetes: !niveau.multi_enquetes })}
        />
        <Case
          nom={
            premier || exportModifiable
              ? "Exporter les fiches"
              : "Exporter les fiches (accordé par le responsable principal)"
          }
          cochee={premier || niveau.droits.includes("exporter_fiches")}
          bloquee={premier || fige || !exportModifiable}
          surClic={() => basculer("exporter_fiches")}
        />
      </div>
      <p className="mt-3 text-[15px]">
        {premier
          ? "Le premier niveau a tous les droits. Ils ne se décochent pas."
          : "Les onglets de chaque personne dépendent des cases cochées ici."}
      </p>

      {!lectureSeule ? (
        <div className="mt-3 flex flex-wrap gap-3">
          <ActionEnDialogue
            key={`renommer-${niveau.id}`}
            bouton="Renommer ce niveau"
            titre={`Renommer « ${niveau.nom} »`}
            valider="Renommer"
            action={(donnees) => renommer(niveau.id, donnees)}
          >
            <Champ libelle="Nouveau nom" name="nom" defaultValue={niveau.nom} required />
          </ActionEnDialogue>
          {!premier ? (
            <ActionEnDialogue
              key={`supprimer-${niveau.id}`}
              bouton="Supprimer ce niveau"
              variante="retrait"
              titre={`Supprimer « ${niveau.nom} » ?`}
              valider="Oui, supprimer"
              action={() => supprimer(niveau.id)}
            >
              <p>Seul un niveau sans aucun membre peut être supprimé.</p>
            </ActionEnDialogue>
          ) : null}
        </div>
      ) : null}
    </section>
  );
}
