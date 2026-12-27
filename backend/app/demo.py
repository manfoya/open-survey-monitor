# backend/app/demo.py
"""
Remplit une base VIDE avec une enquête fictive proche des maquettes, pour essayer
l'application. Les mots de passe sont tirés au hasard et affichés une seule fois.

    python -m app.demo
    python -m app.demo --recommencer    (DEMO=1 seulement) vide la base puis la remplit

La source est fictive : son adresse n'existe pas, aucune synchro n'est planifiée ni en
attente, et une synchro lancée à la main échoue sans toucher aux fiches.
"""

import argparse
import random
import secrets
from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import text
from sqlalchemy.orm import Session

from app import main as _application  # noqa: F401  (charge tous les modèles)
from app.connecteurs import REGISTRE, Connecteur, SoumissionSource, VariableSource
from app.core.database import Base, SessionLocal
from app.core.demo import base_reservee, demo_active
from app.core.secret_source import chiffrer
from app.core.security import get_password_hash
from app.models.controles import AffectationZone, Decision, Regle, ZoneEnquete
from app.models.donnees import EtatSynchro, OrigineSynchro, Soumission, Synchro, Validite
from app.models.enquetes import (
    TOUS_LES_DROITS, Enquete, Membre, Niveau, StatutEnquete, TypeSource,
)
from app.models.messages_enquetes import CibleMessage
from app.models.users import User
from app.services import evaluations, messages_enquetes, quotas_enquetes
from app.services.enquetes import creer_enquete
from app.services.synchro import executer
from app.services.variables import enregistrer_variables, lister_variables

ADRESSE = "https://csweb.demo.invalid"
FUSEAU = "Africa/Porto-Novo"

# Un compte par situation : leurs mots de passe sont affichés.
AFFICHES = {
    "admin": "Administrateur",
    "adjovi": "Directrice",
    "armand": "Superviseur",
    "carine": "Contrôleuse",
    "codjo": "Agent",
}

NIVEAUX = [
    ("Directeur", TOUS_LES_DROITS),
    ("Superviseur", [
        "voir_details_controles", "evaluer_soumissions", "valider_invalides",
        "rejeter_valides", "gerer_membres", "gerer_quotas", "gerer_zones",
        "envoyer_messages", "exporter_fiches",
    ]),
    ("Contrôleur", [
        "voir_details_controles", "evaluer_soumissions", "gerer_membres", "gerer_quotas",
        "gerer_zones", "envoyer_messages",
    ]),
    ("Agent", ["collecter"]),
]

# identifiant: (position, chef, code agent)
EQUIPE = {
    "adjovi": (1, None, None),
    "armand": (2, "adjovi", None),
    "carine": (3, "armand", None),
    "moussa.c": (3, "armand", None),
    "codjo": (4, "carine", "001"),
    "aicha": (4, "carine", "002"),
    "rachid.b": (4, "moussa.c", "003"),
    "mariam.k": (4, "moussa.c", "004"),
    "sena.d": (4, "moussa.c", "005"),
    "awa.s": (4, "moussa.c", "006"),
}

VARIABLES = [
    VariableSource("AGENT", "Code de l'agent"),
    VariableSource("DATE", "Date de l'entretien"),
    VariableSource("DEBUT", "Heure de début"),
    VariableSource("FIN", "Heure de fin"),
    VariableSource("LATITUDE", "Latitude", "nombre"),
    VariableSource("LONGITUDE", "Longitude", "nombre"),
    VariableSource("ETAT", "Résultat de la visite", "liste",
                   [("1", "Complet"), ("2", "Partiel"), ("3", "Refus")]),
    VariableSource("COMMUNE", "Commune", "liste",
                   [("1", "Cotonou"), ("2", "Abomey-Calavi"), ("3", "Porto-Novo")]),
    VariableSource("SEXE", "Sexe", "liste", [("1", "Homme"), ("2", "Femme")]),
    VariableSource("AGE", "Âge", "nombre"),
    VariableSource("TAILLE", "Taille du ménage", "nombre"),
    VariableSource("BIENS", "Biens du ménage", "choix_multiple",
                   [("A", "Radio"), ("B", "Téléphone"), ("C", "Vélo"), ("D", "Moto")]),
]
FONCTIONS = {
    "AGENT": ("agent", None), "DATE": ("date", None), "DEBUT": ("debut", "HHMM"),
    "FIN": ("fin", "HHMM"), "LATITUDE": ("latitude", None),
    "LONGITUDE": ("longitude", None), "ETAT": ("statut", None),
}
IMPORTANTES = ["COMMUNE", "SEXE", "AGE", "TAILLE"]

# Zone de chaque équipe : (nom, latitude, longitude)
ZONES = {"carine": ("Cadjèhoun", 6.3600, 2.3900), "moussa.c": ("Akpakpa", 6.3650, 2.4600)}
RAYON_METRES = 800
METRES_PAR_DEGRE = 111_195  # de latitude

# La fiche qui raconte la démonstration : 3 minutes, à 400 m du bord de la zone de Codjo.
# Placée le dernier jour rempli, elle reste invalide et sans décision.
FICHE_DE_CODJO = "demo-codjo"

REGLES = {
    "duree_minimale": {"minutes": 15},
    "heures_travail": {"debut": "07:00", "fin": "19:00"},
    "jours_interdits": {"jours_semaine": [7], "dates": []},
    "gps": {},
    "max_par_jour": {"maximum": 20},
    "doublon": {},
}

# Ce qui rend une fiche remarquable, répété au fil des fiches.
CAS = [
    "normale", "normale", "normale", "courte", "normale", "sans_gps", "normale", "partielle",
    "normale", "normale", "loin", "normale", "refus", "normale", "tard", "normale", "doublon",
    "normale", "statut_inconnu", "normale",
]


class BaseNonVide(Exception):
    pass


def _source(lignes: list):
    class SourceDeDemonstration(Connecteur):
        def tester_connexion(self):
            return True

        def lister_variables(self):
            return VARIABLES

        def lire_soumissions(self):
            yield lignes

    return SourceDeDemonstration


def _jours(aujourdhui):
    """Les jours ouvrés (hors dimanche) des sept jours passés, et le jour même."""
    jours = [aujourdhui - timedelta(days=n) for n in range(7, -1, -1)]
    return [jour for jour in jours if jour.isoweekday() != 7]


def _debut(jour, rang: int, minute: int, dernier: bool) -> datetime:
    if not dernier:
        return datetime.combine(jour, time(8 + 2 * rang, minute))
    # Le jour même, tout est fini à 11 h : la base est remplie la nuit, et un visiteur du
    # matin verrait sinon les fiches de l'après-midi.
    return datetime.combine(jour, time(8)) + timedelta(minutes=45 * rang + minute % 10)


def _fiche_de_codjo(jour) -> SoumissionSource:
    _, chef, code = EQUIPE["codjo"]
    _, latitude, longitude = ZONES[chef]
    return SoumissionSource(FICHE_DE_CODJO, {
        "AGENT": code, "DATE": jour.isoformat(), "DEBUT": "1057", "FIN": "1100",
        "LATITUDE": round(latitude + (RAYON_METRES + 400) / METRES_PAR_DEGRE, 6),
        "LONGITUDE": longitude,
        "ETAT": "1", "COMMUNE": "1", "SEXE": "2", "AGE": 34, "TAILLE": 5, "BIENS": ["A", "B"],
    })


def _fiches(aujourdhui) -> list:
    hasard = random.Random(2026)
    lignes, numero = [], 0
    agents = [(nom, chef, code) for nom, (position, chef, code) in EQUIPE.items() if code]
    jours = _jours(aujourdhui)
    for jour in jours:
        dernier = jour == jours[-1]
        for _, chef, code in agents:
            precedente = None
            for rang in range(hasard.randint(2, 4)):
                cas = CAS[numero % len(CAS)]
                numero += 1
                _, latitude, longitude = ZONES[chef]
                debut = _debut(jour, rang, hasard.randint(0, 50), dernier)
                duree = 6 if cas == "courte" else hasard.randint(20, 30 if dernier else 45)
                if cas == "tard" and not dernier:
                    debut = debut.replace(hour=19, minute=20)
                reponses = {
                    "AGENT": code,
                    "DATE": jour.isoformat(),
                    "DEBUT": debut.strftime("%H%M"),
                    "FIN": (debut + timedelta(minutes=duree)).strftime("%H%M"),
                    "LATITUDE": round(latitude + hasard.uniform(-0.002, 0.002), 6),
                    "LONGITUDE": round(longitude + hasard.uniform(-0.002, 0.002), 6),
                    "ETAT": {"partielle": "2", "refus": "3", "statut_inconnu": "9"}.get(cas, "1"),
                    "COMMUNE": "1",
                    "SEXE": hasard.choice(["1", "2"]),
                    "AGE": hasard.randint(18, 75),
                    "TAILLE": hasard.randint(1, 9),
                    "BIENS": sorted(hasard.sample("ABCD", hasard.randint(1, 3))),
                }
                if cas == "sans_gps":
                    reponses["LATITUDE"] = reponses["LONGITUDE"] = None
                if cas == "loin":
                    reponses["LATITUDE"] = round(latitude + 0.05, 6)
                if cas == "doublon" and precedente:
                    reponses = dict(precedente)
                precedente = reponses
                lignes.append(SoumissionSource(f"demo-{numero:04d}", reponses))
    lignes.append(_fiche_de_codjo(jours[-1]))
    return lignes


def _compte(db: Session, username: str, mots_de_passe: dict, **champs) -> User:
    mot_de_passe = secrets.token_urlsafe(9)
    mots_de_passe[username] = mot_de_passe
    user = User(username=username, password_hash=get_password_hash(mot_de_passe), **champs)
    db.add(user)
    db.flush()
    return user


def _enquete(db, nom, type_source, niveaux, statut=StatutEnquete.preparation) -> Enquete:
    enquete = creer_enquete(db, nom=nom, type_source=type_source, fuseau_horaire=FUSEAU)
    premier = db.query(Niveau).filter_by(enquete_id=enquete.id, position=1).one()
    premier.nom, premier.multi_enquetes = niveaux[0][0], True
    for position, (nom_niveau, droits) in enumerate(niveaux[1:], start=2):
        db.add(Niveau(enquete_id=enquete.id, position=position, nom=nom_niveau,
                      droits=list(droits)))
    enquete.statut = statut
    db.flush()
    return enquete


def _membre(db, enquete, user, position, chef=None, code=None) -> Membre:
    niveau = db.query(Niveau).filter_by(enquete_id=enquete.id, position=position).one()
    membre = Membre(
        user_id=user.id, enquete_id=enquete.id, niveau_id=niveau.id,
        chef_id=chef.id if chef else None, code_agent=code,
    )
    db.add(membre)
    db.flush()
    return membre


def _regler_variables(db: Session, enquete: Enquete):
    enregistrer_variables(db, enquete, VARIABLES)
    for variable in lister_variables(db, enquete.id):
        if variable.nom_source in FONCTIONS:
            variable.fonction, variable.format_date = FONCTIONS[variable.nom_source]
        if variable.nom_source == "ETAT":
            variable.valeurs_statut = {"complet": ["1"], "partiel": ["2"], "refus": ["3"]}
        if variable.nom_source in IMPORTANTES:
            variable.rang_fiche = IMPORTANTES.index(variable.nom_source)


def _synchroniser(db: Session, enquete: Enquete, lignes: list):
    """Par la vraie chaîne de synchro, avec une source en mémoire le temps de l'appel."""
    synchro = Synchro(
        enquete_id=enquete.id, origine=OrigineSynchro.manuelle, etat=EtatSynchro.en_cours,
        debut=datetime.now(timezone.utc),
    )
    db.add(synchro)
    db.commit()
    vrai = REGISTRE["cspro"]
    REGISTRE["cspro"] = _source(lignes)
    try:
        executer(db, synchro.id)
    finally:
        REGISTRE["cspro"] = vrai
    if synchro.etat != EtatSynchro.reussie:
        raise RuntimeError(f"La synchro de démonstration a échoué : {synchro.erreur}")


def _decider(db: Session, membre: Membre, validite: Validite, decision: Decision,
             motif: str, sous: list, nombre: int):
    fiches = (
        db.query(Soumission)
        .filter(
            Soumission.enquete_id == membre.enquete_id, Soumission.validite == validite,
            Soumission.id_source != FICHE_DE_CODJO,
            Soumission.membre_id.in_([m.id for m in sous]),
        )
        .order_by(Soumission.id).limit(nombre).all()
    )
    for fiche in fiches:
        evaluations.decider(
            db, membre, fiche.id, decision, evaluations.version(fiche), motif
        )


def _quotas(db: Session, membres: dict):
    directeur = membres["adjovi"]
    for description, champ, valeur, cible in [
        ("Femmes interrogées", "SEXE", "2", 150),
        ("Personnes de 60 ans et plus", "AGE", "60", 40),
    ]:
        quota = quotas_enquetes.creer(db, directeur, description, {
            "combinator": "and",
            "rules": [{
                "field": champ, "value": valeur,
                "operator": "greater_equal" if champ == "AGE" else "equals",
            }],
        })
        quotas_enquetes.fixer_objectif(db, directeur, quota.id, directeur.id, cible)
        for nom in ["carine", "codjo", "aicha"]:
            part = cible // 3 if nom == "carine" else cible // 10
            quotas_enquetes.fixer_objectif(db, directeur, quota.id, membres[nom].id, part)


def remplir(db: Session, aujourdhui=None) -> dict:
    """Renvoie {identifiant: mot de passe}. Refuse une base qui contient déjà des données."""
    aujourdhui = aujourdhui or datetime.now(ZoneInfo(FUSEAU)).date()
    if db.query(User.id).first() or db.query(Enquete.id).first():
        raise BaseNonVide(
            "La base contient déjà des données : la démonstration ne remplit qu'une base vide."
        )

    mots_de_passe = {}
    _compte(db, "admin", mots_de_passe, est_admin=True)
    comptes = {nom: _compte(db, nom, mots_de_passe) for nom in [*EQUIPE, "ines.t"]}
    _compte(db, "ancien.agent", mots_de_passe, est_actif=False)

    menages = _enquete(db, "Ménages 2026", TypeSource.cspro, NIVEAUX, StatutEnquete.active)
    menages.config_source = {"adresse": ADRESSE, "dictionnaire": "MENAGES_DEMO_DICT"}
    menages.secret_source = chiffrer(
        {"username": "lecteur.demo", "password": secrets.token_urlsafe(12)}
    )
    membres = {}
    for nom, (position, chef, code) in EQUIPE.items():
        membres[nom] = _membre(db, menages, comptes[nom], position, membres.get(chef), code)
    for chef, (nom, latitude, longitude) in ZONES.items():
        zone = ZoneEnquete(
            enquete_id=menages.id, nom=nom, latitude=latitude, longitude=longitude,
            rayon_metres=RAYON_METRES,
        )
        db.add(zone)
        db.flush()
        db.add(AffectationZone(
            enquete_id=menages.id, zone_id=zone.id, membre_id=membres[chef].id
        ))
    for type_regle, parametres in REGLES.items():
        db.add(Regle(
            enquete_id=menages.id, type=type_regle, active=True, parametres=parametres
        ))
    _regler_variables(db, menages)

    sante = _enquete(db, "Santé scolaire", TypeSource.kobo, [
        ("Coordination", TOUS_LES_DROITS), ("Contrôleur", []), ("Agent", ["collecter"]),
    ])
    _membre(db, sante, comptes["ines.t"], 1)

    marches = _enquete(
        db, "Marchés 2025", TypeSource.cspro,
        [("Responsable", TOUS_LES_DROITS), ("Enquêteur", ["collecter"])],
        StatutEnquete.terminee,
    )
    responsable = _membre(db, marches, comptes["adjovi"], 1)
    _membre(db, marches, comptes["mariam.k"], 2, responsable, "001")

    _synchroniser(db, menages, _fiches(aujourdhui))

    agents = [m for nom, m in membres.items() if EQUIPE[nom][2]]
    sous_carine = [membres["codjo"], membres["aicha"]]
    _decider(db, membres["carine"], Validite.a_evaluer, Decision.validee,
             "Vérifié avec l'agent.", sous_carine, 1)
    _decider(db, membres["carine"], Validite.a_evaluer, Decision.rejetee,
             "Entretien à refaire.", sous_carine, 1)
    _decider(db, membres["armand"], Validite.invalide, Decision.validee,
             "Durée courte justifiée.", agents, 1)
    _quotas(db, membres)
    messages_enquetes.envoyer(
        db, membres["adjovi"], CibleMessage.tous, "Bienvenue",
        "Pensez à synchroniser vos tablettes chaque soir.",
    )
    messages_enquetes.envoyer(
        db, membres["carine"], CibleMessage.membre, "Fiches courtes",
        "Codjo, vérifie la durée de tes entretiens.", membre_id=membres["codjo"].id,
    )
    db.commit()
    return mots_de_passe


def vider(db: Session):
    """
    Toutes les tables de l'application. Les identifiants repartent de 1, et les mots de
    passe changent : les sessions ouvertes sont fermées.
    """
    tables = ", ".join(f'"{table.name}"' for table in Base.metadata.sorted_tables)
    # Plutôt échouer, et le dire, que d'attendre toute la nuit une requête bloquée.
    db.execute(text("SET LOCAL lock_timeout = '30s'"))
    db.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))


def recommencer(db: Session):
    """Relancée après un échec, elle repart d'une base vide : elle suffit à réparer."""
    vider(db)
    remplir(db)


def main(arguments=None):
    analyse = argparse.ArgumentParser(prog="python -m app.demo")
    analyse.add_argument(
        "--recommencer", action="store_true",
        help="vide la base puis la remplit à nouveau (DEMO=1 seulement)",
    )
    choix = analyse.parse_args(arguments)
    # Même vide, une base qui n'est pas réservée à la démonstration n'est pas remplie.
    if not base_reservee():
        raise SystemExit("Le nom de la base de DATABASE_URL doit finir par _demo.")
    if choix.recommencer:
        return _recommencer()
    with SessionLocal() as db:
        try:
            mots_de_passe = remplir(db)
        except BaseNonVide as erreur:
            raise SystemExit(str(erreur))
    print("Démonstration prête. Notez ces mots de passe, ils ne seront plus affichés.\n")
    for identifiant, role in AFFICHES.items():
        print(f"  {role:<15} {identifiant:<10} {mots_de_passe[identifiant]}")


def _recommencer():
    if not demo_active():
        raise SystemExit("--recommencer efface la base : il faut DEMO=1.")
    try:
        with SessionLocal() as db:
            recommencer(db)
    except Exception as erreur:
        # Un code d'erreur et un message sur la sortie d'erreur : le cron le signale.
        raise SystemExit(
            f"La remise à zéro de la démonstration a échoué : {type(erreur).__name__}, "
            f"{str(erreur).splitlines()[0] if str(erreur) else 'sans détail'}\n"
            "La base peut être incomplète. Relancez la même commande."
        )
    print("Démonstration remise à zéro.")


if __name__ == "__main__":
    main()
