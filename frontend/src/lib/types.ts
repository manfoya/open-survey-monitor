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

export type CompteAdmin = Compte & { enquetes: string[] };

export type Enquete = {
  id: number;
  nom: string;
  statut: StatutEnquete;
  fuseau_horaire: string;
  type_source: TypeSource;
};

export type EnqueteAdmin = Enquete & { responsable: Compte | null };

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
  erreur: string | null;
};
