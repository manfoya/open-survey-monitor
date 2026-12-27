import Link from "next/link";

import { ActionEnDialogue } from "@/composants/action-en-dialogue";
import { Attente } from "@/composants/attente";
import { classesBouton, TitreDePage } from "@/composants/ui";
import { api } from "@/lib/api";
import { contexte } from "@/lib/contexte";
import { peut } from "@/lib/droits";
import type { Adresse } from "@/lib/filtres";
import { momentLong } from "@/lib/format";
import type { Message, MembreEquipe, Niveau, PageMessages } from "@/lib/types";

import { envoyerMessage } from "./actions";
import { ChampsMessage } from "./champs";

const TAILLE = 20;

function destinataires(m: Message) {
  if (m.cible === "tous") return m.envoye_par_moi ? "toute mon équipe" : "toute son équipe";
  return m.cible === "niveau" ? `tout le niveau « ${m.cible_nom} »` : (m.cible_nom ?? "une personne");
}

export default async function Messages({
  params,
  searchParams,
}: {
  params: Promise<{ enqueteId: string }>;
  searchParams: Promise<Adresse>;
}) {
  const { enqueteId } = await params;
  const ctx = await contexte(enqueteId);
  // Le cadre affiche déjà le refus.
  if (!ctx) return null;
  const { enquete, moi } = ctx;
  const base = `/enquetes/${enqueteId}`;
  const ecrit = peut(moi, "envoyer_messages") && enquete.statut !== "terminee";
  const page = Math.min(1_000_000, Math.max(1, Math.trunc(Number((await searchParams).page)) || 1));

  const [liste, membres, niveaux] = await Promise.all([
    api<PageMessages>(`${base}/messages?page=${page}&taille=${TAILLE}`),
    ecrit ? api<Pick<MembreEquipe, "id" | "username">[]>(`${base}/membres`) : [],
    ecrit ? api<Niveau[]>(`${base}/niveaux`) : [],
  ]);
  const personnes = membres
    .filter((m) => m.id !== moi.membre_id)
    .map((m) => ({ id: m.id, nom: m.username }))
    .sort((a, b) => a.nom.localeCompare(b.nom, "fr"));
  const chemin = `${base}/messages`;

  return (
    <main className="max-w-3xl space-y-4 px-3 py-5 tab:px-6">
      <TitreDePage
        action={
          ecrit && personnes.length ? (
            <ActionEnDialogue
              bouton="Écrire un message"
              variante="plein"
              titre="Écrire un message"
              valider="Envoyer"
              action={envoyerMessage.bind(null, enquete.id)}
            >
              <ChampsMessage
                niveaux={niveaux
                  .filter((n) => n.position > moi.niveau.position)
                  .map((n) => ({ id: n.id, nom: n.nom }))}
                personnes={personnes}
              />
              <p className="text-[15px]">Un message envoyé ne peut pas être repris.</p>
            </ActionEnDialogue>
          ) : null
        }
      >
        Messages
      </TitreDePage>
      {liste.total === 0 ? <p>Aucun message.</p> : null}
      <ul aria-label="Messages" className="space-y-4">
        {liste.elements.map((m) => (
          <li key={m.id}>
            <article className="space-y-2 border-2 border-encre p-4">
              <h2 className="text-xl break-words">{m.titre}</h2>
              <p className="text-[15px] text-second">
                {m.envoye_par_moi ? `Envoyé à ${destinataires(m)}` : `Reçu de ${m.expediteur}`},{" "}
                {momentLong(m.envoye_le, enquete.fuseau_horaire)}
              </p>
              {/* Toujours du texte : jamais de HTML ni de liens. */}
              <p className="break-words whitespace-pre-wrap">{m.contenu}</p>
            </article>
          </li>
        ))}
      </ul>
      {liste.total > TAILLE ? (
        <nav aria-label="Pages des messages" className="flex flex-wrap gap-3">
          {page > 1 ? (
            <Link href={`${chemin}?page=${page - 1}`} className={classesBouton("contour")}>
              Plus récents
              <Attente />
            </Link>
          ) : null}
          {page * TAILLE < liste.total ? (
            <Link href={`${chemin}?page=${page + 1}`} className={classesBouton("contour")}>
              Plus anciens
              <Attente />
            </Link>
          ) : null}
        </nav>
      ) : null}
    </main>
  );
}
