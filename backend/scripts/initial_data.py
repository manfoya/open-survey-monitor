# backend/scripts/initial_data.py

import sys
import os

# On utilise os.path.dirname pour pouvoir trouver le dossier app
# peu importe d'où on lance le script dans le terminal.
sys.path.append(os.path.join(os.path.dirname(__file__), '..'))

from sqlalchemy.orm import Session
from app.core.database import SessionLocal
from app.models.users import User, RoleEnum
from app.models.zones import Affectation, Zone
from app.models.quotas import UserQuota, Quota
from app.models.survey import SurveyData
from app.core.security import get_password_hash
from app.models.settings import GlobalSettings

def init_db(db: Session):
    """
    Sert à créer les données minimales pour que l'application démarre.
    """
    # 1. On vérifie d'abord si un compte existe avant de créer,
    # cela permet de relancer le script 10 fois sans créer 10 erreurs ou doublons.
    if db.query(User).first():
        print("Un compte existe déjà. Rien à faire.")
        return

    username = os.getenv("FIRST_USER_USERNAME", "").strip()
    password = os.getenv("FIRST_USER_PASSWORD", "")
    if not username or not password.strip():
        sys.exit(
            "Erreur : la base ne contient aucun compte. Définissez "
            "FIRST_USER_USERNAME et FIRST_USER_PASSWORD dans le fichier .env."
        )

    print("Création du premier compte (Directeur)...")
    user = User(
        username=username,
        password_hash=get_password_hash(password),
        role=RoleEnum.directeur,
        cspro_code=None # Un directeur n'enquête pas
    )
    db.add(user)
    db.commit()
    print("Directeur créé !")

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
