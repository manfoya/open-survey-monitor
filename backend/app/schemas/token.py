# backend/app/schemas/token.py

from pydantic import BaseModel
from typing import Optional

# Indispensable pour la route /login
# Le serveur renverra : {"access_token": "eyJhbGci...", "token_type": "bearer"}
class Token(BaseModel):
    access_token: str
    token_type: str
    # À renvoyer à la prochaine connexion depuis le même appareil.
    appareil: str

# La même session, après un changement de mot de passe.
class JetonNouveau(BaseModel):
    access_token: str
    token_type: str

# Sert à lire les données décryptées à l'intérieur du Token
class TokenData(BaseModel):
    username: Optional[str] = None
