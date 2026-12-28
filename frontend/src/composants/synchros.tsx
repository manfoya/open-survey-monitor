import type { Synchro } from "@/lib/types";

export const ETATS_SYNCHRO: Record<Synchro["etat"], string> = {
  en_attente: "en attente",
  en_cours: "en cours",
  reussie: "réussie",
  echec: "en échec",
};

export const AVIS_RETARD = {
  aucune: "Aucune synchro pour le moment.",
  retard: "La synchro automatique est en retard.",
};

export function quand(date: string, fuseau: string) {
  return new Intl.DateTimeFormat("fr-FR", {
    dateStyle: "medium",
    timeStyle: "short",
    timeZone: fuseau,
  }).format(new Date(date));
}

export function Synchros({
  synchros,
  fuseau,
  avecFiches,
}: {
  synchros: Synchro[];
  fuseau: string;
  /** Les fiches illisibles de chaque synchro : pas au portail admin. */
  avecFiches?: boolean;
}) {
  return (
    <section>
      <h3 className="mb-2.5 text-[23px]">Dernières synchros</h3>
      {synchros.length === 0 ? (
        <p>Aucune synchro pour le moment.</p>
      ) : (
        <ul aria-label="Dernières synchros" className="border-2 border-encre">
          {synchros.slice(0, avecFiches ? 20 : 5).map((s) => (
            <li key={s.id} className="border-b border-filet px-3.5 py-2 last:border-b-0">
              <p>
                <strong className={s.etat === "echec" ? "text-invalide" : ""}>
                  {ETATS_SYNCHRO[s.etat][0].toUpperCase() + ETATS_SYNCHRO[s.etat].slice(1)}
                </strong>
                , {quand(s.fin ?? s.demandee_le, fuseau)} ({s.origine === "planifiee" ? "planifiée" : "manuelle"})
              </p>
              {s.etat === "reussie" ? (
                <p className="text-[15px]">
                  {s.lues} lues, {s.ajoutees} ajoutées, {s.modifiees} modifiées, {s.supprimees}{" "}
                  supprimées, {s.illisibles} illisibles
                </p>
              ) : null}
              {s.erreur ? <p className="text-[15px] break-words">{s.erreur}</p> : null}
              {avecFiches && s.fiches_illisibles.length ? (
                <details>
                  <summary className="min-h-11 cursor-pointer py-2 font-bold">
                    Fiches illisibles ({s.illisibles})
                  </summary>
                  <ul className="text-[15px]">
                    {s.fiches_illisibles.map((f) => (
                      <li key={f.id_source} className="py-1 break-all">
                        {f.id_source} : {f.raison}
                      </li>
                    ))}
                  </ul>
                </details>
              ) : null}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
