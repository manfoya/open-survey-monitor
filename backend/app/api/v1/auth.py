# backend/app/api/v1/auth.py

from datetime import timedelta
from fastapi import APIRouter, Body, Depends, Form, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session

# imports internes
from app.api.deps import get_current_user
from app.core.database import get_db
from app.core.demo import ROLES, demo_active
from app.core.security import (
    ACCESS_TOKEN_EXPIRE_MINUTES, create_access_token, get_password_hash, verify_password,
)
from app.models.users import User
from app.schemas.demo import ModeDemo, SessionDemo
from app.schemas.enquetes import CompteOut, MotDePasseIn
from app.schemas.token import JetonNouveau, Token
from app.services import connexion
from app.services.comptes import par_identifiant
from app.services.trace import tracer

router = APIRouter()

# Vérifiée quand le compte n'existe pas, pour que la réponse prenne le même temps.
EMPREINTE_FACTICE = get_password_hash("aucun-compte-n-a-ce-mot-de-passe")

def _reserver(db: Session, identifiant: str, appareil: str) -> str:
    """Compte un essai de mot de passe, et le refuse s'il faut encore attendre."""
    essai = connexion.cle(identifiant, appareil)
    attente = connexion.reserver_essai(db, essai)
    if attente:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Trop d'essais. Attendez {attente} secondes puis réessayez.",
            headers={"Retry-After": str(attente)},
        )
    return essai

@router.post("/login", response_model=Token)
def login_for_access_token(
    # OAuth2PasswordRequestForm injecte automatiquement username/password depuis le formulaire.
    # Dans Swagger, cela correspond au cadenas vert "Authorize".
    form_data: OAuth2PasswordRequestForm = Depends(), 
    appareil: str = Form("", max_length=200),
    db: Session = Depends(get_db)
):
    """
    Authentifie l'utilisateur et retourne un jeton JWT.
    """
    
    identifiant = form_data.username.lower()
    essai = _reserver(db, identifiant, appareil)

    # 1. Recherche de l'utilisateur
    user = par_identifiant(db, identifiant)

    # 2. Vérification (Existence + Mot de passe)
    # On utilise une seule erreur générique pour ne pas aider un attaquant à deviner si le user existe.
    correct = verify_password(
        form_data.password, user.password_hash if user else EMPREINTE_FACTICE
    )
    if not user or not correct or not user.est_actif:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    connexion.oublier(db, essai)
    if not connexion.appareil_reconnu(identifiant, appareil):
        appareil = connexion.nouvel_appareil(identifiant)

    # 3. Création du Token
    # Le 'subject' est l'identifiant unique dans le token. Ici on utilise le username.
    access_token_expires = timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    access_token = create_access_token(
        subject=user.username,
        password_hash=user.password_hash,
        expires_delta=access_token_expires
    )
    
    # 4. Réponse
    return {"access_token": access_token, "token_type": "bearer", "appareil": appareil}


@router.get("/moi", response_model=CompteOut)
def lire_mon_compte(user: User = Depends(get_current_user)):
    """Qui est connecté, admin ou non."""
    return user


@router.post("/mot-de-passe", response_model=JetonNouveau)
def changer_mon_mot_de_passe(
    donnees: MotDePasseIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Les jetons déjà émis deviennent invalides : la session en cours continue avec celui
    qui est rendu.
    """
    essai = _reserver(db, user.username, donnees.appareil)
    # Pas de 401 : la session reste valable.
    if not verify_password(donnees.actuel, user.password_hash):
        raise HTTPException(status_code=400, detail="Le mot de passe actuel est incorrect.")
    user.password_hash = get_password_hash(donnees.nouveau)
    if user.est_admin:
        tracer(db, user, "Mot de passe changé", compte=user)
    connexion.oublier(db, essai)
    jeton = create_access_token(subject=user.username, password_hash=user.password_hash)
    return {"access_token": jeton, "token_type": "bearer"}


@router.get("/demo", response_model=ModeDemo)
def lire_mode_demo():
    """Publique : l'interface choisit sa page de connexion d'après elle."""
    return ModeDemo(active=demo_active())


@router.post("/demo", response_model=SessionDemo)
def entrer_en_demo(role: str = Body("", embed=True), db: Session = Depends(get_db)):
    """Ouvre une session pour un rôle de la démonstration, sans mot de passe."""
    if not demo_active():
        raise HTTPException(status_code=404, detail="Not Found")
    if role not in ROLES:
        raise HTTPException(status_code=400, detail="Rôle inconnu.")
    user = par_identifiant(db, ROLES[role])
    # Pendant la remise à zéro, le personnage n'existe pas encore.
    if not user or not user.est_actif or user.est_admin:
        raise HTTPException(
            status_code=503,
            detail="La démonstration se prépare. Réessayez dans un instant.",
        )
    jeton = create_access_token(subject=user.username, password_hash=user.password_hash)
    return {"access_token": jeton, "token_type": "bearer"}
