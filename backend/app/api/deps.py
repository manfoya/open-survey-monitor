# backend/app/api/deps.py

import hmac

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from jose import jwt, JWTError
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import SECRET_KEY, ALGORITHM, empreinte_mot_de_passe
from app.models.users import User
from app.schemas.token import TokenData

# Indique à Swagger où aller chercher le token si on n'est pas connecté
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login")

def get_current_user(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)):
    """
    Décode le token, vérifie si elle est encore valide et récupère l'utilisateur en BDD.
    """
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        username: str = payload.get("sub")
        if username is None:
            raise credentials_exception
        token_data = TokenData(username=username)
    except JWTError:
        raise credentials_exception
        
    user = db.query(User).filter(User.username == token_data.username.lower()).first()
    if user is None or not user.est_actif:
        raise credentials_exception
    # Jeton émis avant le dernier changement de mot de passe.
    if not hmac.compare_digest(
        str(payload.get("pwd", "")), empreinte_mot_de_passe(user.password_hash)
    ):
        raise credentials_exception
    return user

def get_ancien_user(current_user: User = Depends(get_current_user)):
    """
    Routes de l'ancien modèle : réservées aux comptes qui ont un rôle.
    Les admins ne voient aucune donnée, et un compte sans rôle n'appartient
    qu'aux nouvelles enquêtes.
    """
    if current_user.est_admin or current_user.role is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Accès refusé.")
    return current_user

def get_admin(current_user: User = Depends(get_current_user)):
    if not current_user.est_admin:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Réservé aux administrateurs.")
    return current_user
