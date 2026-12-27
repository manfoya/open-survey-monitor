# backend/app/core/secret_source.py
"""Chiffrement des identifiants des sources, avec une clé distincte de SECRET_KEY."""

import base64
import hashlib
import json
import os

from cryptography.fernet import Fernet, InvalidToken

from app.core.security import SECRET_KEY

SOURCE_SECRET_KEY = os.getenv("SOURCE_SECRET_KEY", "").strip()
if len(SOURCE_SECRET_KEY) < 32 or SOURCE_SECRET_KEY == SECRET_KEY:
    raise RuntimeError(
        "La variable d'environnement SOURCE_SECRET_KEY est obligatoire : 32 caractères "
        "minimum, différente de SECRET_KEY. Générez-la avec : openssl rand -hex 32"
    )

_fernet = Fernet(base64.urlsafe_b64encode(hashlib.sha256(SOURCE_SECRET_KEY.encode()).digest()))


def chiffrer(secret: dict) -> str:
    return _fernet.encrypt(json.dumps(secret).encode()).decode()


def dechiffrer(chiffre: str) -> dict:
    try:
        return json.loads(_fernet.decrypt(chiffre.encode()))
    except InvalidToken:
        # Sans la cause : rien du secret ne doit remonter dans une trace.
        raise ValueError(
            "Le secret de la source est illisible (SOURCE_SECRET_KEY a changé ?) : "
            "saisissez-le à nouveau."
        ) from None
