import Link from "next/link";

import { ActionEnDialogue } from "@/composants/action-en-dialogue";
import { Niveaux } from "@/composants/niveaux";
import { AVIS_RETARD, ETATS_SYNCHRO, quand, Synchros } from "@/composants/synchros";
import { Champ, Etiquette, Selection, TitreDePage } from "@/composants/ui";
import { api } from "@/lib/api";
import type {
  CompteAdmin,
  EnqueteAdmin,
  Niveau,
  Source,
  StatutEnquete,
  Synchro,
  TypeSource,
} from "@/lib/types";

import {
  ajouterNiveau,
  changerStatut,
  creerEnquete,
  nommerResponsable,
  reglerNiveau,
  reglerSource,
  renommerEnquete,
  renommerNiveau,
  supprimerEnquete,
  supprimerNiveau,
} from "../actions";
import { estAdmin } from "../admin";

import { TesterConnexion } from "./tester";

const STATUTS: Record<StatutEnquete, string> = {
  preparation: "En préparation",
  active: "Active",
  terminee: "Terminée",
};
const SOURCES: Record<TypeSource, string> = { cspro: "CSPro", kobo: "Kobo" };
function NouvelleEnquete() {
  return (
    <ActionEnDialogue
      bouton="Créer une enquête"
      variante="plein"
      titre="Créer une enquête"
      valider="Créer"
      action={creerEnquete}
    >
      <Champ libelle="Nom de l'enquête" name="nom" required />
      <Selection libelle="Source des données" name="type_source" defaultValue="cspro">
        <option value="cspro">CSPro</option>
        <option value="kobo">Kobo</option>
      </Selection>
      <Champ
        libelle="Fuseau horaire"
        name="fuseau_horaire"
        defaultValue="Africa/Porto-Novo"
        list="fuseaux"
        required
      />
      <datalist id="fuseaux">
        {Intl.supportedValuesOf("timeZone").map((fuseau) => (
          <option key={fuseau} value={fuseau} />
        ))}
      </datalist>
    </ActionEnDialogue>
  );
}

type Disparition = { fiches: number; membres: number };

const nombre = (n: number, mot: string) => `${n} ${mot}${n > 1 ? "s" : ""}`;

function BoutonsDeStatut({
  enquete,
  disparition,
}: {
  enquete: EnqueteAdmin;
  disparition: Disparition | null;
}) {
  const passer = (statut: StatutEnquete) => changerStatut.bind(null, enquete.id, statut);
  return (
    <div className="flex flex-wrap gap-3">
      {enquete.statut !== "terminee" ? (
        <ActionEnDialogue
          bouton="Renommer"
          titre={`Renommer « ${enquete.nom} »`}
          valider="Enregistrer le nom"
          action={renommerEnquete.bind(null, enquete.id)}
        >
          <Champ libelle="Nouveau nom de l'enquête" name="nom" defaultValue={enquete.nom} required />
        </ActionEnDialogue>
      ) : null}
      {enquete.statut === "preparation" ? (
        <ActionEnDialogue
          bouton="Activer l'enquête"
          variante="plein"
          titre={`Activer « ${enquete.nom} » ?`}
          valider="Activer"
          action={passer("active")}
        >
          <p>Il faut au moins deux niveaux et un responsable principal.</p>
        </ActionEnDialogue>
      ) : null}
      {enquete.statut === "terminee" ? (
        <ActionEnDialogue
          bouton="Rouvrir l'enquête"
          titre={`Rouvrir « ${enquete.nom} » ?`}
          valider="Rouvrir"
          action={passer("active")}
        >
          <p>L&apos;enquête redevient active et peut de nouveau être modifiée.</p>
        </ActionEnDialogue>
      ) : (
        <ActionEnDialogue
          bouton="Terminer l'enquête"
          variante="retrait"
          titre={`Terminer « ${enquete.nom} » ?`}
          valider="Oui, terminer"
          action={passer("terminee")}
        >
          <p>L&apos;enquête passe en lecture seule pour tout le monde. Elle pourra être rouverte.</p>
        </ActionEnDialogue>
      )}
      {disparition ? (
        <ActionEnDialogue
          key={enquete.id}
          bouton="Supprimer définitivement"
          variante="retrait"
          titre={`Supprimer « ${enquete.nom} » ?`}
          valider="Supprimer définitivement"
          action={supprimerEnquete.bind(null, enquete.id)}
        >
          <p>
            Vont disparaître : {nombre(disparition.fiches, "fiche")} et{" "}
            {nombre(disparition.membres, "membre")} de cette enquête. Les comptes restent.
          </p>
          <p className="font-bold">C&apos;est définitif : rien ne permet de revenir en arrière.</p>
          <Champ libelle="Retapez le nom de l'enquête" name="nom" autoComplete="off" required />
        </ActionEnDialogue>
      ) : null}
    </div>
  );
}

function BlocSource({
  enquete,
  source,
  derniere,
}: {
  enquete: EnqueteAdmin;
  source: Source;
  derniere?: Synchro;
}) {
  return (
    <section className="space-y-3 border-2 border-encre p-4">
      <h3 className="text-xl">Source</h3>
      <div>
        <p>{SOURCES[enquete.type_source]}</p>
        {enquete.type_source === "cspro" ? (
          <>
            {source.config?.adresse ? <p className="break-all">{source.config.adresse}</p> : null}
            <p>Mot de passe : {source.secret_defini ? "enregistré" : "aucun"}</p>
          </>
        ) : null}
        <p>
          Dernière synchro :{" "}
          {derniere
            ? `${ETATS_SYNCHRO[derniere.etat]}, ${quand(derniere.fin ?? derniere.demandee_le, enquete.fuseau_horaire)}`
            : "aucune"}
        </p>
      </div>
      {enquete.type_source === "kobo" ? (
        <p>Le réglage d&apos;une source Kobo n&apos;est pas encore disponible.</p>
      ) : (
        <div className="space-y-3">
          {enquete.statut !== "terminee" ? (
            <ActionEnDialogue
              bouton="Régler la source"
              titre="Régler la source CSPro"
              valider="Enregistrer"
              action={reglerSource.bind(null, enquete.id)}
            >
              <p>Demandez ces informations à la personne qui gère CSWeb.</p>
              <Champ
                libelle="Adresse du serveur CSWeb"
                name="adresse"
                type="url"
                defaultValue={source.config?.adresse}
                required
                aide="L'adresse utilisée par les tablettes, en https:// (exemple : https://csweb.exemple.invalid)."
              />
              <Champ
                libelle="Dictionnaire"
                name="dictionnaire"
                defaultValue={source.config?.dictionnaire}
                required
                aide="Le nom interne du questionnaire dans CSWeb, par exemple MENAGES_DICT."
              />
              <Champ
                libelle="Identifiant CSWeb"
                name="username"
                autoComplete="off"
                required={!source.secret_defini}
                aide="Un compte créé dans CSWeb, réservé à l'application et en lecture seule, pas un compte d'ici (exemple : suivi_lecture)."
              />
              <Champ
                libelle="Mot de passe CSWeb"
                name="password"
                type="password"
                autoComplete="new-password"
                required={!source.secret_defini}
                aide={`Celui de ce compte CSWeb.${
                  source.secret_defini
                    ? " Laissez l'identifiant et le mot de passe vides pour garder ceux enregistrés. Si l'adresse ou le dictionnaire change, saisissez-les à nouveau."
                    : ""
                }`}
              />
            </ActionEnDialogue>
          ) : null}
          <TesterConnexion key={enquete.id} enqueteId={enquete.id} />
        </div>
      )}
    </section>
  );
}

function BlocResponsable({ enquete, comptes }: { enquete: EnqueteAdmin; comptes: CompteAdmin[] }) {
  const actuel = enquete.responsable;
  const possibles = comptes.filter((c) => !c.est_admin && c.est_actif && c.id !== actuel?.id);
  return (
    <section className="space-y-3 border-2 border-encre p-4">
      <h3 className="text-xl">Responsable principal</h3>
      <p>{actuel ? actuel.username : "Aucun"}</p>
      {enquete.statut !== "terminee" ? (
        <ActionEnDialogue
          bouton={actuel ? "Nommer quelqu'un d'autre" : "Nommer un responsable"}
          titre="Responsable principal"
          valider={actuel ? "Remplacer le responsable" : "Nommer"}
          action={nommerResponsable.bind(null, enquete.id)}
        >
          <Selection libelle="Compte" name="username" required defaultValue="">
            <option value="" disabled>
              Choisir un compte
            </option>
            {possibles.map((c) => (
              <option key={c.id} value={c.username}>
                {c.username}
              </option>
            ))}
          </Selection>
          {actuel ? (
            <label className="flex items-start gap-2.5">
              <input type="checkbox" required className="mt-0.5 h-[22px] w-[22px] flex-none accent-appli" />
              <span>
                Je confirme : {actuel.username} ne sera plus responsable principal et n&apos;aura
                plus accès à cette enquête.
              </span>
            </label>
          ) : null}
        </ActionEnDialogue>
      ) : null}
    </section>
  );
}

async function Detail({ enquete }: { enquete: EnqueteAdmin }) {
  const base = `/admin/enquetes/${enquete.id}`;
  const [niveaux, source, synchros, comptes, disparition] = await Promise.all([
    api<Niveau[]>(`${base}/niveaux`),
    api<Source>(`${base}/source`),
    api<Synchro[]>(`${base}/synchros`),
    api<CompteAdmin[]>("/admin/comptes"),
    enquete.statut === "terminee" ? api<Disparition>(`${base}/suppression`) : null,
  ]);
  return (
    <>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-[28px]">{enquete.nom}</h2>
        <BoutonsDeStatut enquete={enquete} disparition={disparition} />
      </div>
      <div className="grid gap-5 tab:grid-cols-2">
        <BlocSource enquete={enquete} source={source} derniere={synchros[0]} />
        <BlocResponsable enquete={enquete} comptes={comptes} />
      </div>
      <Niveaux
        key={enquete.id}
        niveaux={niveaux}
        lectureSeule={enquete.statut === "terminee"}
        ajouter={ajouterNiveau.bind(null, enquete.id)}
        regler={reglerNiveau.bind(null, enquete.id)}
        renommer={renommerNiveau.bind(null, enquete.id)}
        supprimer={supprimerNiveau.bind(null, enquete.id)}
      />
      <Synchros synchros={synchros} fuseau={enquete.fuseau_horaire} />
    </>
  );
}

export default async function Enquetes({
  searchParams,
}: {
  searchParams: Promise<{ enquete?: string }>;
}) {
  if (!(await estAdmin())) return null;
  const enquetes = await api<EnqueteAdmin[]>("/admin/enquetes");
  const demandee = Number((await searchParams).enquete);
  const choisie = enquetes.find((e) => e.id === demandee) ?? enquetes[0];

  return (
    <main className="grid pc:grid-cols-[460px_minmax(0,1fr)]">
      <section className="min-w-0">
        <div className="px-4 pt-5 pb-4 tab:px-6">
          <TitreDePage action={<NouvelleEnquete />}>Enquêtes</TitreDePage>
        </div>
        {enquetes.length === 0 ? <p className="px-4 pb-4 tab:px-6">Aucune enquête.</p> : null}
        <ul>
          {enquetes.map((e) => (
            <li key={e.id} className="border-t border-filet">
              <Link
                href={`/admin/enquetes?enquete=${e.id}#detail`}
                aria-current={e.id === choisie?.id ? "true" : undefined}
                className={`flex min-h-20 items-center justify-between gap-3 px-4 py-3 tab:px-6 ${
                  e.id === choisie?.id ? "bg-leger" : ""
                }`}
              >
                <span className="min-w-0">
                  <strong className="block font-titre text-[21px]">{e.nom}</strong>
                  <span className="text-[15px]">
                    {SOURCES[e.type_source]}, {e.responsable?.username ?? "sans responsable"}
                  </span>
                  {e.avis_synchro.echec ? (
                    <strong className="block text-invalide">La dernière synchro a échoué.</strong>
                  ) : null}
                  {e.avis_synchro.retard ? (
                    <strong className="block">{AVIS_RETARD[e.avis_synchro.retard]}</strong>
                  ) : null}
                </span>
                <Etiquette>{STATUTS[e.statut]}</Etiquette>
              </Link>
            </li>
          ))}
        </ul>
        <p className="border-t border-filet px-4 py-4 text-[15px] tab:px-6">
          L&apos;administrateur prépare les enquêtes. Il ne voit ni les fiches, ni la carte, ni les
          quotas.
        </p>
      </section>
      <section
        id="detail"
        aria-label="Détail de l'enquête"
        className="min-w-0 space-y-6 border-t-2 border-encre px-4 py-6 tab:px-6 pc:border-t-0 pc:border-l-2"
      >
        {choisie ? <Detail enquete={choisie} /> : <p>Créez une première enquête.</p>}
      </section>
    </main>
  );
}
