# backend/app/core/security.py

from datetime import datetime, timedelta, timezone
from typing import Any, Union, Optional
from jose import jwt
from passlib.context import CryptContext
import hashlib
import hmac
import os
import dotenv

# Charger les variables d'environnement depuis le fichier .env
dotenv.load_dotenv()

# Configuration de bcrypt avec une version compatible
pwd_context = CryptContext(
    schemes=["bcrypt"],
    deprecated="auto",
    bcrypt__rounds=12
)

# Sans clé secrète, les jetons pourraient être forgés : on refuse de démarrer.
SECRET_KEY = os.getenv("SECRET_KEY", "").strip()
if not SECRET_KEY:
    raise RuntimeError(
        "La variable d'environnement SECRET_KEY est obligatoire. "
        "Définissez-la dans le fichier .env (ex. : openssl rand -hex 32)."
    )
if len(SECRET_KEY) < 32:
    raise RuntimeError(
        "La variable d'environnement SECRET_KEY doit contenir au moins 32 caractères. "
        "Générez-en une avec : openssl rand -hex 32"
    )
ALGORITHM = os.getenv("ALGORITHM", "HS256")
ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "720"))

MOT_DE_PASSE_MIN = 8
# bcrypt ignore tout ce qui dépasse 72 octets.
MOT_DE_PASSE_MAX_OCTETS = 72

def verifier_mot_de_passe(password: str) -> str:
    """Règles d'un nouveau mot de passe. Le message ne le recopie jamais."""
    if not password.strip() or len(password) < MOT_DE_PASSE_MIN:
        raise ValueError(f"Le mot de passe doit contenir au moins {MOT_DE_PASSE_MIN} caractères.")
    if len(password.encode("utf-8")) > MOT_DE_PASSE_MAX_OCTETS:
        raise ValueError(f"Le mot de passe ne doit pas dépasser {MOT_DE_PASSE_MAX_OCTETS} octets.")
    return password

def verify_password(plain_password: str, hashed_password: str) -> bool:
    """
    Compare un mot de passe brut (saisi par l'utilisateur) avec le hash stocké.
    Passlib s'occupe de la complexité (extraire l'aléat, re-hacher, comparer).
    """
    return pwd_context.verify(plain_password, hashed_password)

def get_password_hash(password: str) -> str:
    """
    Génère le hash sécurisé à stocker en base de données.
    Exemple de sortie : $2b$12$EixZaYVK1...
    """
    return pwd_context.hash(password)

def empreinte_mot_de_passe(password_hash: str) -> str:
    """
    Placée dans le jeton : elle change avec le mot de passe, ce qui invalide les
    jetons déjà émis. Le HMAC ne permet pas de retrouver le hash.
    """
    return hmac.new(SECRET_KEY.encode(), password_hash.encode(), hashlib.sha256).hexdigest()[:32]

def create_access_token(
    subject: Union[str, Any], password_hash: str, expires_delta: Optional[timedelta] = None
) -> str:
    """
    Génère le jeton JWT (JSON Web Token).
    C'est le "badge d'accès" temporaire que le Frontend enverra à chaque requête.
    """
    if expires_delta:
        expire = datetime.now(timezone.utc) + expires_delta
    else:
        expire = datetime.now(timezone.utc) + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    
    # "sub" (Subject) est un champ standard JWT pour dire "à qui appartient ce token"
    to_encode = {"exp": expire, "sub": str(subject), "pwd": empreinte_mot_de_passe(password_hash)}
    
    encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
    return encoded_jwt
