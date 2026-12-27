import { ActionEnDialogue } from "@/composants/action-en-dialogue";
import { Alerte, Champ, Etiquette, Selection, TitreDePage } from "@/composants/ui";
import { api } from "@/lib/api";
import { contexte } from "@/lib/contexte";
import { peut } from "@/lib/droits";
import { nombreDeFiches } from "@/lib/format";
import type { MembreEquipe, Objectif, Quota, VariableDeQuota } from "@/lib/types";

import { activerQuota, creerQuota, fixerObjectif, supprimerObjectif } from "./actions";
import { Condition } from "./condition";

const comptes = (realises: number, aEvaluer: number) =>
  `${nombreDeFiches(realises)} valide${realises > 1 ? "s" : ""}, ${aEvaluer} à évaluer`;

function Avancement({ objectif }: { objectif: Objectif }) {
  const { cible, realises, a_evaluer, taux } = objectif;
  const part = (n: number) => (cible ? Math.min(100, (n * 100) / cible) : 0);
  const valide = part(realises);
  return (
    <div className="space-y-1">
      <p>
        <strong className="font-titre text-xl">
          {realises} sur {cible}
        </strong>
        {taux === null ? "" : ` (${taux.toLocaleString("fr-FR")} %)`}
        {a_evaluer ? `, ${a_evaluer} à évaluer` : ""}
        {realises > cible ? (
          <strong className="ml-2 whitespace-nowrap text-valide">Dépassé de {realises - cible}</strong>
        ) : null}
      </p>
      <div aria-hidden="true" className="flex h-5 border-2 border-encre bg-white">
        <span className="bg-appli" style={{ width: `${valide}%` }} />
        <span className="bg-quota" style={{ width: `${Math.min(100 - valide, part(a_evaluer))}%` }} />
      </div>
    </div>
  );
}

export default async function Quotas({ params }: { params: Promise<{ enqueteId: string }> }) {
  const { enqueteId } = await params;
  const ctx = await contexte(enqueteId);
  // Le cadre affiche déjà le refus.
  if (!ctx) return null;
  const { enquete, moi } = ctx;
  const base = `/enquetes/${enqueteId}`;
  const gere = peut(moi, "gerer_quotas") && enquete.statut !== "terminee";

  const [quotas, membres, variables] = await Promise.all([
    api<Quota[]>(`${base}/quotas`),
    api<(Pick<MembreEquipe, "id" | "username">)[]>(`${base}/membres`),
    gere ? api<VariableDeQuota[]>(`${base}/quotas/variables`) : [],
  ]);
  // Ceux dont je fixe les objectifs : les personnes sous moi, et moi au premier niveau.
  const possibles = membres
    .filter((m) => m.id !== moi.membre_id || moi.niveau.position === 1)
    .sort((a, b) => a.username.localeCompare(b.username, "fr"));
  const fixable = (o: Objectif) => o.membre_id !== moi.membre_id || moi.niveau.position === 1;

  return (
    <main className="space-y-4 px-3 py-5 tab:px-6">
      <TitreDePage
        action={
          gere && variables.length ? (
            <ActionEnDialogue
              bouton="Créer un quota"
              variante="plein"
              titre="Créer un quota"
              valider="Créer"
              action={creerQuota.bind(null, enquete.id)}
            >
              <Champ libelle="Nom du quota" name="description" required />
              <Condition variables={variables} />
            </ActionEnDialogue>
          ) : null
        }
      >
        Quotas
      </TitreDePage>
      {gere && !variables.length ? (
        <p>Aucune question n&apos;est encore connue : importez les variables avant de créer un quota.</p>
      ) : null}
      {quotas.length === 0 ? <p>Aucun quota.</p> : null}

      <div className="grid gap-5 pc:grid-cols-2">
        {quotas.map((q) => {
          const mien = q.objectifs.find((o) => o.membre_id === moi.membre_id);
          const autres = q.objectifs.filter((o) => o.membre_id !== moi.membre_id);
          const lignes = mien && fixable(mien) ? [mien, ...autres] : autres;
          const sansObjectif = possibles.filter(
            (p) => !q.objectifs.some((o) => o.membre_id === p.id),
          );
          return (
            <section
              key={q.id}
              aria-label={q.description}
              className="min-w-0 space-y-3 border-2 border-encre p-4"
            >
              <div className="flex flex-wrap items-start justify-between gap-2">
                <h2 className="min-w-0 text-[23px] break-words">{q.description}</h2>
                {q.est_actif ? null : <Etiquette>Désactivé</Etiquette>}
              </div>
              <p className="break-words">{q.condition}</p>
              {q.signalements.map((s) => (
                <Alerte key={s} genre="info">
                  {s}
                </Alerte>
              ))}
              <div>
                <h3 className="text-xl">{mien ? "Votre objectif" : "Avancement"}</h3>
                {mien ? <Avancement objectif={mien} /> : <p>{comptes(q.realises, q.a_evaluer)}</p>}
              </div>

              {lignes.length ? (
                <ul aria-label="Objectifs par personne" className="border-t-2 border-encre">
                  {lignes.map((o) => (
                    <li
                      key={o.membre_id}
                      aria-label={o.username}
                      className="space-y-2 border-b border-filet py-2"
                    >
                      <p className="font-bold break-words">
                        {o.username}
                        {o.retire ? " (retiré)" : ""}
                      </p>
                      <Avancement objectif={o} />
                      {gere && fixable(o) ? (
                        <div className="flex flex-wrap gap-2">
                          {o.retire ? null : (
                            <ActionEnDialogue
                              bouton="Changer"
                              titre={`Objectif de ${o.username}`}
                              valider="Enregistrer"
                              action={fixerObjectif.bind(null, enquete.id, q.id)}
                            >
                              <input type="hidden" name="membre_id" value={o.membre_id} />
                              <Champ
                                libelle="Nombre de fiches visé"
                                name="cible"
                                type="number"
                                min={0}
                                max={1_000_000}
                                defaultValue={o.cible}
                                required
                              />
                            </ActionEnDialogue>
                          )}
                          <ActionEnDialogue
                            bouton="Supprimer"
                            variante="retrait"
                            titre={`Supprimer l'objectif de ${o.username} ?`}
                            valider="Oui, supprimer"
                            action={supprimerObjectif.bind(null, enquete.id, q.id, o.membre_id)}
                          >
                            <p>Les fiches ne changent pas.</p>
                          </ActionEnDialogue>
                        </div>
                      ) : null}
                    </li>
                  ))}
                </ul>
              ) : null}

              <div className="flex flex-wrap gap-2">
                {gere && q.est_actif && sansObjectif.length ? (
                  <ActionEnDialogue
                    bouton="Fixer un objectif"
                    titre={`Objectif : ${q.description}`}
                    valider="Fixer"
                    action={fixerObjectif.bind(null, enquete.id, q.id)}
                  >
                    <Selection libelle="Personne" name="membre_id" required defaultValue="">
                      <option value="" disabled>
                        Choisir une personne
                      </option>
                      {sansObjectif.map((p) => (
                        <option key={p.id} value={p.id}>
                          {p.username}
                        </option>
                      ))}
                    </Selection>
                    <Champ
                      libelle="Nombre de fiches visé"
                      name="cible"
                      type="number"
                      min={0}
                      max={1_000_000}
                      required
                    />
                  </ActionEnDialogue>
                ) : null}
                {q.modifiable && enquete.statut !== "terminee" ? (
                  <ActionEnDialogue
                    bouton={q.est_actif ? "Désactiver" : "Réactiver"}
                    variante={q.est_actif ? "retrait" : "contour"}
                    titre={q.est_actif ? `Désactiver « ${q.description} » ?` : `Réactiver « ${q.description} » ?`}
                    valider={q.est_actif ? "Oui, désactiver" : "Réactiver"}
                    action={activerQuota.bind(null, enquete.id, q.id, !q.est_actif)}
                  >
                    <p>
                      {q.est_actif
                        ? "Le quota reste visible, marqué désactivé. Il n'est pas supprimé."
                        : "Le quota redevient actif."}
                    </p>
                  </ActionEnDialogue>
                ) : null}
              </div>
            </section>
          );
        })}
      </div>
    </main>
  );
}
