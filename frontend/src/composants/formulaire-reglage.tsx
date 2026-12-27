"use client";

import { useRouter } from "next/navigation";
import { useState, useTransition, type FormEvent, type ReactNode } from "react";

import type { Resultat } from "./action-en-dialogue";
import { AvisRecalcul } from "./avis-recalcul";
import { Dialogue } from "./dialogue";
import { useNonEnregistre } from "./non-enregistre";
import { Alerte, Bouton } from "./ui";

/**
 * Un réglage écrit dans la page : il signale ce qui n'est pas enregistré, et demande
 * une confirmation avant un changement qui recalcule toutes les fiches.
 */
export function FormulaireReglage({
  nom,
  action,
  recalcul = null,
  modifie = false,
  lectureSeule = false,
  surEnregistre,
  children,
}: {
  /** Le nom du formulaire, pour les lecteurs d'écran. */
  nom: string;
  action: (donnees: FormData) => Promise<Resultat>;
  /** Le nombre de fiches recalculées ; nul si ce changement ne recalcule rien. */
  recalcul?: number | null;
  /** Un changement fait sans passer par un champ (carte, boutons). */
  modifie?: boolean;
  lectureSeule?: boolean;
  surEnregistre?: () => void;
  children: ReactNode;
}) {
  const [saisi, setSaisi] = useState(false);
  const [aConfirmer, setAConfirmer] = useState<FormData | null>(null);
  const [resultat, setResultat] = useState<Resultat | null>(null);
  const [enCours, demarrer] = useTransition();
  const router = useRouter();
  const nonEnregistre = !lectureSeule && (saisi || modifie);
  useNonEnregistre(nonEnregistre);

  function envoyer(donnees: FormData) {
    demarrer(async () => {
      const retour = await action(donnees);
      setResultat(retour);
      setAConfirmer(null);
      if (retour.erreur) return;
      setSaisi(false);
      surEnregistre?.();
      if (retour.vers) router.push(retour.vers, { scroll: false });
    });
  }

  function soumettre(evenement: FormEvent<HTMLFormElement>) {
    evenement.preventDefault();
    const donnees = new FormData(evenement.currentTarget);
    setResultat(null);
    if (recalcul === null) envoyer(donnees);
    else setAConfirmer(donnees);
  }

  const toucher = () => {
    setSaisi(true);
    setResultat(null);
  };

  return (
    <form aria-label={nom} onSubmit={soumettre} onInput={toucher} onChange={toucher} className="space-y-3">
      <fieldset disabled={lectureSeule || enCours} className="min-w-0 space-y-3">
        {children}
      </fieldset>
      {resultat?.erreur ? <Alerte>{resultat.erreur}</Alerte> : null}
      {resultat && !resultat.erreur && !nonEnregistre ? (
        <Alerte genre="reussite">Enregistré.</Alerte>
      ) : null}
      {nonEnregistre ? (
        <p role="status" className="font-bold">
          Changements non enregistrés.
        </p>
      ) : null}
      {lectureSeule ? null : (
        <Bouton type="submit" disabled={enCours}>
          {enCours ? "En cours…" : "Enregistrer"}
        </Bouton>
      )}
      <Dialogue
        ouvert={aConfirmer !== null}
        surChangement={(ouvert) => !ouvert && setAConfirmer(null)}
        titre="Recalculer les fiches ?"
      >
        <div className="space-y-4">
          <AvisRecalcul fiches={recalcul ?? 0} />
          <div className="flex flex-wrap gap-3">
            <Bouton disabled={enCours} onClick={() => aConfirmer && envoyer(aConfirmer)}>
              {enCours ? "En cours…" : "Enregistrer et recalculer"}
            </Bouton>
            <Bouton variante="contour" onClick={() => setAConfirmer(null)}>
              Annuler
            </Bouton>
          </div>
        </div>
      </Dialogue>
    </form>
  );
}
