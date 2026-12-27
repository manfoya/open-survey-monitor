import Link from "next/link";

import { ActionEnDialogue } from "@/composants/action-en-dialogue";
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

import { changerStatut, creerEnquete, nommerResponsable, reglerSource } from "../actions";
import { estAdmin } from "../admin";

import { Niveaux } from "./niveaux";
import { TesterConnexion } from "./tester";

const STATUTS: Record<StatutEnquete, string> = {
  preparation: "En préparation",
  active: "Active",
  terminee: "Terminée",
};
const SOURCES: Record<TypeSource, string> = { cspro: "CSPro", kobo: "Kobo" };
const ETATS: Record<Synchro["etat"], string> = {
  en_attente: "en attente",
  en_cours: "en cours",
  reussie: "réussie",
  echec: "en échec",
};

function quand(date: string, fuseau: string) {
  return new Intl.DateTimeFormat("fr-FR", {
    dateStyle: "medium",
    timeStyle: "short",
    timeZone: fuseau,
  }).format(new Date(date));
}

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

function BoutonsDeStatut({ enquete }: { enquete: EnqueteAdmin }) {
  const passer = (statut: StatutEnquete) => changerStatut.bind(null, enquete.id, statut);
  return (
    <div className="flex flex-wrap gap-3">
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
            ? `${ETATS[derniere.etat]}, ${quand(derniere.fin ?? derniere.demandee_le, enquete.fuseau_horaire)}`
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
              <Champ
                libelle="Adresse du serveur CSWeb"
                name="adresse"
                type="url"
                defaultValue={source.config?.adresse}
                required
              />
              <Champ
                libelle="Dictionnaire"
                name="dictionnaire"
                defaultValue={source.config?.dictionnaire}
                required
              />
              <Champ
                libelle="Identifiant CSWeb"
                name="username"
                autoComplete="off"
                required={!source.secret_defini}
              />
              <Champ
                libelle="Mot de passe CSWeb"
                name="password"
                type="password"
                autoComplete="new-password"
                required={!source.secret_defini}
                aide={
                  source.secret_defini
                    ? "Laissez les deux vides pour garder ceux enregistrés. Si l'adresse ou le dictionnaire change, saisissez-les à nouveau."
                    : undefined
                }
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

function Synchros({ synchros, fuseau }: { synchros: Synchro[]; fuseau: string }) {
  return (
    <section>
      <h3 className="mb-2.5 text-[23px]">Dernières synchros</h3>
      {synchros.length === 0 ? (
        <p>Aucune synchro pour le moment.</p>
      ) : (
        <ul className="border-2 border-encre">
          {synchros.slice(0, 5).map((s) => (
            <li key={s.id} className="border-b border-filet px-3.5 py-2 last:border-b-0">
              <p>
                <strong className={s.etat === "echec" ? "text-invalide" : ""}>
                  {ETATS[s.etat][0].toUpperCase() + ETATS[s.etat].slice(1)}
                </strong>
                , {quand(s.fin ?? s.demandee_le, fuseau)} ({s.origine})
              </p>
              {s.etat === "reussie" ? (
                <p className="text-[15px]">
                  {s.lues} lues, {s.ajoutees} ajoutées, {s.modifiees} modifiées, {s.supprimees}{" "}
                  supprimées, {s.illisibles} illisibles
                </p>
              ) : null}
              {s.erreur ? <p className="text-[15px] break-words">{s.erreur}</p> : null}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

async function Detail({ enquete }: { enquete: EnqueteAdmin }) {
  const base = `/admin/enquetes/${enquete.id}`;
  const [niveaux, source, synchros, comptes] = await Promise.all([
    api<Niveau[]>(`${base}/niveaux`),
    api<Source>(`${base}/source`),
    api<Synchro[]>(`${base}/synchros`),
    api<CompteAdmin[]>("/admin/comptes"),
  ]);
  return (
    <>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-[28px]">{enquete.nom}</h2>
        <BoutonsDeStatut enquete={enquete} />
      </div>
      <div className="grid gap-5 tab:grid-cols-2">
        <BlocSource enquete={enquete} source={source} derniere={synchros[0]} />
        <BlocResponsable enquete={enquete} comptes={comptes} />
      </div>
      <Niveaux
        key={enquete.id}
        enqueteId={enquete.id}
        niveaux={niveaux}
        lectureSeule={enquete.statut === "terminee"}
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
