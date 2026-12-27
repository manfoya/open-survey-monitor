# backend/app/api/v1/auth.py

from datetime import timedelta
from fastapi import APIRouter, Depends, Form, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session

# imports internes
from app.api.deps import get_current_user
from app.core.database import get_db
from app.core.security import (
    ACCESS_TOKEN_EXPIRE_MINUTES, create_access_token, get_password_hash, verify_password,
)
from app.models.users import User
from app.schemas.enquetes import CompteOut
from app.schemas.token import Token
from app.services import connexion
from app.services.comptes import par_identifiant

router = APIRouter()

# Vérifiée quand le compte n'existe pas, pour que la réponse prenne le même temps.
EMPREINTE_FACTICE = get_password_hash("aucun-compte-n-a-ce-mot-de-passe")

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
    essai = connexion.cle(identifiant, appareil)
    attente = connexion.reserver_essai(db, essai)
    if attente:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Trop d'essais. Attendez {attente} secondes puis réessayez.",
            headers={"Retry-After": str(attente)},
        )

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
