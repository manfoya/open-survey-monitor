"use client";

import { unstable_rethrow, useRouter } from "next/navigation";
import { useState, useTransition, type FormEvent } from "react";

import { Alerte, Bouton } from "@/composants/ui";
import type { DecisionPermise } from "@/lib/types";

import { decider, type Issue } from "./actions";

const PERDUE = "Décision non enregistrée, réessayez.";

// Hors du composant : la fiche suivante le remplace sous le doigt. Un second appui ne
// doit rien décider, ni pendant l'envoi, ni juste après sur le bouton qui décide d'un
// seul appui.
let envoiEnCours = false;
let pauseJusqua = 0;

export function Decisions({
  enqueteId,
  ficheId,
  version,
  actions,
  ici,
  suivante,
}: {
  enqueteId: number;
  ficheId: number;
  version: string;
  actions: DecisionPermise[];
  ici: string;
  suivante?: string;
}) {
  const [saisie, setSaisie] = useState<DecisionPermise["decision"] | null>(null);
  const [motif, setMotif] = useState("");
  const [issue, setIssue] = useState<Issue | null>(null);
  const [enCours, demarrer] = useTransition();
  const router = useRouter();

  function envoyer(decision: DecisionPermise["decision"], texte: string) {
    if (envoiEnCours || (!texte && Date.now() < pauseJusqua)) return;
    envoiEnCours = true;
    setIssue(null);
    demarrer(async () => {
      // La pause ne sert que si la fiche à l'écran change.
      let pause = 0;
      try {
        const resultat = await decider(enqueteId, ficheId, decision, version, texte);
        setIssue(resultat);
        if (resultat.etat === "enregistree" || resultat.etat === "conflit") pause = 700;
        if (resultat.etat === "enregistree") {
          setSaisie(null);
          setMotif("");
          if (suivante) router.push(suivante);
        }
        if (resultat.etat === "conflit") {
          setSaisie(null);
          router.replace(ici, { scroll: false });
          router.refresh();
        }
      } catch (erreur) {
        unstable_rethrow(erreur);
        setIssue({ etat: "perdue" });
      } finally {
        envoiEnCours = false;
        pauseJusqua = Date.now() + pause;
      }
    });
  }

  const choisir = (action: DecisionPermise) => {
    setIssue(null);
    if (!action.motif_obligatoire) return envoyer(action.decision, "");
    setSaisie(action.decision);
  };

  function confirmer(evenement: FormEvent) {
    evenement.preventDefault();
    if (saisie && motif.trim()) envoyer(saisie, motif.trim());
  }

  const message = issue ? (
    issue.etat === "enregistree" ? (
      <Alerte genre="reussite">Décision enregistrée à votre nom.</Alerte>
    ) : (
      <Alerte>
        {issue.etat === "perdue" ? PERDUE : issue.message}
        {issue.etat === "conflit" ? " Elle a été rechargée." : ""}
      </Alerte>
    )
  ) : null;

  if (actions.length === 0 && !message) return null;
  const rejet = actions.find((a) => a.decision === "rejetee");
  const validation = actions.find((a) => a.decision === "validee");

  return (
    <div className="sticky bottom-0 space-y-3 border-t-2 border-encre bg-white py-3">
      {message}
      {saisie ? (
        <form onSubmit={confirmer} className="space-y-3">
          <label className="block font-bold">
            {saisie === "rejetee" ? "Pourquoi la rejeter ?" : "Pourquoi la valider ?"}
            <textarea
              value={motif}
              onChange={(e) => setMotif(e.target.value)}
              rows={2}
              maxLength={2000}
              required
              autoFocus
              className="mt-1.5 block w-full border-2 border-encre bg-white px-3 py-2 text-[16px] font-normal"
            />
          </label>
          <div className="flex gap-3">
            <Bouton variante="contour" className="flex-1" onClick={() => setSaisie(null)}>
              Annuler
            </Bouton>
            <Bouton
              type="submit"
              variante={saisie === "rejetee" ? "retrait" : "plein"}
              className="flex-[2]"
              disabled={enCours || !motif.trim()}
            >
              {saisie === "rejetee" ? "Confirmer le rejet" : "Confirmer la validation"}
            </Bouton>
          </div>
        </form>
      ) : actions.length ? (
        <div className="flex gap-3">
          {rejet ? (
            <Bouton
              variante="retrait"
              className="flex-1"
              disabled={enCours}
              onClick={() => choisir(rejet)}
            >
              Rejeter
            </Bouton>
          ) : null}
          {validation ? (
            <Bouton className="flex-[2]" disabled={enCours} onClick={() => choisir(validation)}>
              Valider la fiche
            </Bouton>
          ) : null}
        </div>
      ) : null}
    </div>
  );
}
