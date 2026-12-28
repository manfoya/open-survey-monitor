/** Les réponses du serveur utilisées par l'interface. */

export type Droit =
  | "collecter"
  | "voir_details_controles"
  | "evaluer_soumissions"
  | "valider_invalides"
  | "rejeter_valides"
  | "gerer_membres"
  | "gerer_quotas"
  | "gerer_zones"
  | "gerer_regles"
  | "envoyer_messages"
  | "exporter_fiches";

export type StatutEnquete = "preparation" | "active" | "terminee";

export type TypeSource = "cspro" | "kobo";

export type Compte = {
  id: number;
  username: string;
  est_admin: boolean;
  est_actif: boolean;
};

export type CompteAdmin = Compte & { enquetes: string[]; supprimable: boolean };

export type PageHistorique = {
  total: number;
  page: number;
  taille: number;
  elements: {
    id: number;
    fait_le: string;
    acteur: string;
    action: string;
    compte: string | null;
    enquete: string | null;
    detail: string | null;
  }[];
};

export type Enquete = {
  id: number;
  nom: string;
  statut: StatutEnquete;
  fuseau_horaire: string;
  type_source: TypeSource;
  synchro_intervalle_minutes: number | null;
};

export type AvisSynchro = { echec: boolean; retard: "aucune" | "retard" | null };

export type EnqueteAdmin = Enquete & {
  responsable: Compte | null;
  avis_synchro: AvisSynchro;
};

export type MembreAdmin = { membre_id: number; username: string; niveau_id: number };

export type Niveau = {
  id: number;
  position: number;
  nom: string;
  droits: Droit[];
  multi_enquetes: boolean;
};

export type Moi = {
  membre_id: number;
  niveau: Niveau;
};

export type Source = {
  type_source: TypeSource;
  config: { adresse?: string; dictionnaire?: string } | null;
  secret_defini: boolean;
};

export type Synchro = {
  id: number;
  origine: "manuelle" | "planifiee";
  etat: "en_attente" | "en_cours" | "reussie" | "echec";
  demandee_le: string;
  fin: string | null;
  lues: number;
  ajoutees: number;
  modifiees: number;
  supprimees: number;
  illisibles: number;
  fiches_illisibles: { id_source: string; raison: string }[];
  erreur: string | null;
  suppressions_refusees: number | null;
};

export type EtatFiche = "valide" | "invalide" | "a_evaluer" | "partiel" | "refus" | "statut_vide";

export type Probleme = { titre: string; detail: string };

/** Une fiche telle que les listes la donnent, sans ses réponses. */
export type Fiche = {
  id: number;
  id_source: string;
  membre_id: number | null;
  agent: string | null;
  code_agent: string | null;
  statut: "complet" | "partiel" | "refus" | null;
  validite: "valide" | "invalide" | "a_evaluer" | null;
  reponses_changees_depuis_rejet: boolean;
  debut: string | null;
  fin: string | null;
  date_entretien: string | null;
  latitude: number | null;
  longitude: number | null;
  supprimee_le: string | null;
  zones: { id: number; nom: string }[];
  /** Nul sans le droit de voir le détail des contrôles. */
  problemes: Probleme[] | null;
  version: string;
};

export type PageFiches = { total: number; page: number; taille: number; elements: Fiche[] };

export type Comptes = { total: number; a_evaluer: number };

export type Bilan = Comptes & { jours: (Comptes & { jour: string })[] };

export type AgentsParJour = Bilan & {
  membres: (Bilan & { membre_id: number; agent: string; retire: boolean })[];
  sans_membre: Bilan | null;
  sans_date: Comptes;
};

export type Reponse = {
  nom: string;
  libelle: string;
  type: string;
  repetee: boolean;
  disparue: boolean;
  valeur: unknown;
  modalite: unknown;
};

export type Decision = {
  id: number;
  username: string;
  decision: "validee" | "rejetee";
  decide_le: string;
  /** Nuls sans le droit de voir le détail des contrôles. */
  motif: string | null;
  libelles: string[] | null;
};

export type DecisionPermise = {
  decision: "validee" | "rejetee";
  motif_obligatoire: boolean;
};

export type FicheComplete = Fiche & {
  actions: DecisionPermise[];
  position: { texte: string; sur_la_carte: boolean } | null;
  decisions: Decision[];
  importantes: Reponse[];
  fiche: Reponse[];
};

export type AgentFiltrable = {
  membre_id: number;
  agent: string;
  retire: boolean;
  a_une_equipe: boolean;
};

export type Nombres = {
  valides: number;
  invalides: number;
  a_evaluer: number;
  partielles: number;
  refus: number;
  statuts_vides: number;
};

export type FicheSurCarte = {
  id: number;
  etat: EtatFiche;
  membre_id: number | null;
  agent: string | null;
};

export type Point = FicheSurCarte & { latitude: number; longitude: number };

export type Points = {
  points: Point[];
  coupe: boolean;
  sans_position: FicheSurCarte[];
  sans_position_coupe: boolean;
};

export type Zone = {
  id: number;
  nom: string;
  latitude: number;
  longitude: number;
  rayon_metres: number;
};

export type MembreEquipe = {
  id: number;
  username: string;
  est_actif: boolean;
  niveau_id: number;
  chef_id: number | null;
  chef: string | null;
  code_agent: string | null;
  zones: { id: number; nom: string }[];
  fiches: number;
};

export type CodesRecus = {
  variable: string | null;
  valeurs: { valeur: string; fiches: number; libre: boolean }[];
  coupee: boolean;
};

export type ZoneReglee = Zone & { modifiable: boolean; utilisee: boolean };

export type Affectation = {
  id: number;
  zone_id: number;
  membre_id: number;
  date_debut: string | null;
  date_fin: string | null;
  est_active: boolean;
};

export type Objectif = {
  membre_id: number;
  username: string;
  retire: boolean;
  cible: number;
  realises: number;
  a_evaluer: number;
  taux: number | null;
};

export type Quota = {
  id: number;
  description: string;
  est_actif: boolean;
  signalements: string[];
  condition: string;
  modifiable: boolean;
  realises: number;
  a_evaluer: number;
  objectifs: Objectif[];
};

export type VariableDeQuota = {
  nom_source: string;
  libelle: string;
  type: string;
  operateurs: string[];
  modalites: { valeur: string; libelle: string }[];
};

export type Message = {
  id: number;
  expediteur: string;
  cible: "tous" | "niveau" | "membre";
  cible_nom: string | null;
  titre: string;
  contenu: string;
  envoye_le: string;
  envoye_par_moi: boolean;
};

export type PageMessages = { total: number; page: number; taille: number; elements: Message[] };

export type TypeRegle =
  | "duree_minimale"
  | "heures_travail"
  | "jours_interdits"
  | "gps"
  | "max_par_jour"
  | "doublon";

export type Regle = {
  type: TypeRegle;
  active: boolean;
  parametres: {
    minutes?: number;
    debut?: string;
    fin?: string;
    jours_semaine?: number[];
    dates?: string[];
    maximum?: number;
    variables_ignorees?: string[];
  };
};

export type Variable = {
  id: number;
  nom_source: string;
  libelle: string;
  type: string;
  fonction: string | null;
  format_date: string | null;
  valeurs_statut: Record<string, string[]> | null;
  absente_de_la_source: boolean;
  repetee: boolean;
};

export type ValeursRecues = {
  variable: string | null;
  valeurs: { valeur: string; fiches: number }[];
  coupee: boolean;
};

export type TraceExport = {
  id: number;
  username: string;
  fait_le: string;
  filtres_texte: string;
  fiches: number;
};

export type PageExports = { total: number; page: number; taille: number; elements: TraceExport[] };
