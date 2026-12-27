"use client";

import { useRouter } from "next/navigation";
import { useState, useTransition, type FormEvent, type ReactNode } from "react";

import { Dialogue } from "./dialogue";
import { Alerte, Bouton } from "./ui";

/** Ce qu'une action du serveur renvoie : un refus à montrer, ou la page où aller. */
export type Resultat = {
  erreur?: string;
  vers?: string;
  /** Le refus peut être levé : la case « confirmer » à cocher pour renvoyer. */
  aConfirmer?: string;
};

/**
 * Un bouton qui ouvre une fenêtre : des champs ou une demande de confirmation, puis
 * l'action. La fenêtre reste ouverte tant que le serveur refuse.
 */
export function ActionEnDialogue({
  bouton,
  variante = "contour",
  titre,
  valider,
  action,
  children,
}: {
  bouton: string;
  variante?: "plein" | "contour" | "retrait";
  titre: string;
  valider: string;
  action: (donnees: FormData) => Promise<Resultat>;
  children: ReactNode;
}) {
  const [ouvert, setOuvert] = useState(false);
  const [erreur, setErreur] = useState("");
  const [aConfirmer, setAConfirmer] = useState("");
  const [enCours, demarrer] = useTransition();
  const router = useRouter();

  function changer(etat: boolean) {
    setOuvert(etat);
    setErreur("");
    setAConfirmer("");
  }

  function envoyer(evenement: FormEvent<HTMLFormElement>) {
    evenement.preventDefault();
    const donnees = new FormData(evenement.currentTarget);
    demarrer(async () => {
      const resultat = await action(donnees);
      if (resultat.erreur) {
        setAConfirmer(resultat.aConfirmer ?? "");
        return setErreur(resultat.erreur);
      }
      changer(false);
      if (resultat.vers) router.push(resultat.vers);
    });
  }

  return (
    <Dialogue
      ouvert={ouvert}
      surChangement={changer}
      titre={titre}
      declencheur={<Bouton variante={variante}>{bouton}</Bouton>}
    >
      <form onSubmit={envoyer} className="space-y-4">
        {children}
        {erreur ? <Alerte>{erreur}</Alerte> : null}
        {aConfirmer ? (
          <label className="flex items-start gap-2.5">
            <input
              type="checkbox"
              name="confirmer"
              required
              className="mt-0.5 h-[22px] w-[22px] flex-none accent-appli"
            />
            <span>{aConfirmer}</span>
          </label>
        ) : null}
        <div className="flex flex-wrap gap-3">
          <Bouton type="submit" variante={variante === "retrait" ? "retrait" : "plein"} disabled={enCours}>
            {enCours ? "En cours…" : valider}
          </Bouton>
          <Bouton variante="contour" onClick={() => changer(false)}>
            Annuler
          </Bouton>
        </div>
      </form>
    </Dialogue>
  );
}
