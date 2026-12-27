import Link from "next/link";

import { ActionEnDialogue } from "@/composants/action-en-dialogue";
import { Champ, TitreDePage } from "@/composants/ui";
import { api } from "@/lib/api";
import type { CompteAdmin } from "@/lib/types";

import { activerCompte, changerMotDePasse, creerCompte } from "../actions";
import { estAdmin } from "../admin";

const enquetesDe = (compte: CompteAdmin) =>
  compte.est_admin ? "Administrateur" : compte.enquetes.join(", ") || "Aucune enquête";

function NouveauMotDePasse({ libelle = "Mot de passe" }: { libelle?: string }) {
  return (
    <Champ
      libelle={libelle}
      name="password"
      type="password"
      autoComplete="new-password"
      minLength={8}
      required
      aide="8 caractères au minimum."
    />
  );
}

export default async function Comptes({
  searchParams,
}: {
  searchParams: Promise<{ compte?: string }>;
}) {
  if (!(await estAdmin())) return null;
  const comptes = await api<CompteAdmin[]>("/admin/comptes");
  const demande = Number((await searchParams).compte);
  const choisi = comptes.find((c) => c.id === demande) ?? comptes[0];

  return (
    <main className="grid pc:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
      <section className="min-w-0 space-y-5 px-4 py-6 tab:px-6">
        <TitreDePage
          action={
            <ActionEnDialogue
              bouton="Créer un compte"
              variante="plein"
              titre="Créer un compte"
              valider="Créer"
              action={creerCompte}
            >
              <Champ
                libelle="Identifiant du compte"
                name="username"
                autoComplete="off"
                autoCapitalize="none"
                required
              />
              <NouveauMotDePasse />
              <label className="flex min-h-11 items-center gap-2.5">
                <input type="checkbox" name="est_admin" className="h-[22px] w-[22px] accent-appli" />
                Compte administrateur
              </label>
            </ActionEnDialogue>
          }
        >
          Comptes
        </TitreDePage>
        <ul className="border-2 border-encre">
          {comptes.map((c) => (
            <li key={c.id} className="border-b border-filet last:border-b-0">
              <Link
                href={`/admin/comptes?compte=${c.id}#detail`}
                aria-current={c.id === choisi?.id ? "true" : undefined}
                className={`flex min-h-16 items-center justify-between gap-3 px-4 py-2 ${
                  c.id === choisi?.id ? "bg-leger" : ""
                }`}
              >
                <span className="min-w-0">
                  <strong className="block break-words">{c.username}</strong>
                  <span className="text-[15px]">{enquetesDe(c)}</span>
                </span>
                <strong className={`text-[15px] ${c.est_actif ? "text-valide" : "text-invalide"}`}>
                  {c.est_actif ? "Actif" : "Désactivé"}
                </strong>
              </Link>
            </li>
          ))}
        </ul>
      </section>
      <section
        id="detail"
        aria-label="Détail du compte"
        className="carnet min-w-0 border-t-2 border-encre px-4 py-6 tab:px-6 pc:border-t-0 pc:border-l-2"
      >
        {choisi ? (
          <>
            <div className="space-y-4 border-2 border-encre bg-white p-5">
              <div>
                <h2 className="text-2xl break-words">{choisi.username}</h2>
                <p>{enquetesDe(choisi)}</p>
              </div>
              <div key={choisi.id} className="flex flex-wrap gap-3">
                <ActionEnDialogue
                  bouton="Nouveau mot de passe"
                  titre={`Nouveau mot de passe de ${choisi.username}`}
                  valider="Enregistrer"
                  action={changerMotDePasse.bind(null, choisi.id)}
                >
                  <NouveauMotDePasse libelle="Nouveau mot de passe" />
                </ActionEnDialogue>
                {choisi.est_actif ? (
                  <ActionEnDialogue
                    bouton="Désactiver"
                    variante="retrait"
                    titre={`Désactiver ${choisi.username} ?`}
                    valider="Oui, désactiver"
                    action={activerCompte.bind(null, choisi.id, false)}
                  >
                    <p>La personne est déconnectée et ne peut plus se connecter.</p>
                  </ActionEnDialogue>
                ) : (
                  <ActionEnDialogue
                    bouton="Réactiver"
                    titre={`Réactiver ${choisi.username} ?`}
                    valider="Réactiver"
                    action={activerCompte.bind(null, choisi.id, true)}
                  >
                    <p>La personne pourra de nouveau se connecter.</p>
                  </ActionEnDialogue>
                )}
              </div>
            </div>
            <p className="mt-3 bg-white text-[15px]">
              Changer le mot de passe déconnecte la personne partout.
            </p>
          </>
        ) : null}
      </section>
    </main>
  );
}
