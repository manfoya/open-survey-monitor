# backend/scripts/initial_data.py

import sys
import os

# On utilise os.path.dirname pour pouvoir trouver le dossier app
# peu importe d'où on lance le script dans le terminal.
sys.path.append(os.path.join(os.path.dirname(__file__), '..'))

from sqlalchemy.orm import Session
from app.core.database import SessionLocal
from app.models.users import User
from app.models.zones import Affectation, Zone
from app.models.quotas import UserQuota, Quota
from app.models.survey import SurveyData
from app.core.security import get_password_hash, verifier_mot_de_passe
from app.models.settings import GlobalSettings
from app.services.textes import nouvel_identifiant

def init_db(db: Session):
    """
    Sert à créer les données minimales pour que l'application démarre.
    """
    # 1. On vérifie d'abord si un admin existe avant de créer,
    # cela permet de relancer le script 10 fois sans créer 10 erreurs ou doublons.
    if db.query(User).filter(User.est_admin).first():
        print("Un compte admin existe déjà. Rien à faire.")
        return

    username = os.getenv("FIRST_USER_USERNAME", "").strip()
    password = os.getenv("FIRST_USER_PASSWORD", "")
    if not username or not password.strip():
        sys.exit(
            "Erreur : la base ne contient aucun compte admin. Définissez "
            "FIRST_USER_USERNAME et FIRST_USER_PASSWORD dans le fichier .env."
        )
    try:
        verifier_mot_de_passe(password)
    except ValueError as erreur:
        sys.exit(f"Erreur : FIRST_USER_PASSWORD est refusé. {erreur}")
    try:
        username = nouvel_identifiant(username)
    except ValueError as erreur:
        sys.exit(f"Erreur : FIRST_USER_USERNAME est refusé. {erreur}")
    if db.query(User).filter(User.username == username).first():
        sys.exit(
            "Erreur : FIRST_USER_USERNAME est déjà pris par un compte non admin. "
            "Choisissez un autre identifiant."
        )

    print("Création du premier compte (admin)...")
    db.add(User(username=username, password_hash=get_password_hash(password), est_admin=True))
    db.commit()
    print("Compte admin créé !")

def init_global_settings(db: Session):
    """
    Initialise les paramètres globaux de l'application.
    """
    # Exemple d'initialisation des paramètres globaux
    settings = db.query(GlobalSettings).first()
    if not settings:
        print("Initialisation des paramètres globaux...")
        settings = GlobalSettings()
        db.add(settings)
        db.commit()
        print("Paramètres globaux initialisés.")
    else:
        print("Les paramètres globaux existent déjà. Rien à faire.")

def main():
    # Création de la session BDD juste pour ce script
    db = SessionLocal()
    try:
        init_db(db)
        init_global_settings(db)
    finally:
        # Le bloc 'finally' garantit que la connexion est fermée proprement
        # même si le script plante au milieu (ex: erreur réseau).
        db.close()

if __name__ == "__main__":
    main()
