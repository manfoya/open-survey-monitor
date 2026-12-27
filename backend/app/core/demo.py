# backend/app/core/demo.py
"""
Mode démonstration (DEMO=1), éteint par défaut : on entre par un rôle, sans mot de passe,
et rien ne peut être modifié. Le blocage se fait ici, et seulement ici.
"""

import os
import re

from fastapi.responses import JSONResponse

from app.core.database import engine

RIEN_ENREGISTRE = "Démonstration : rien n'est enregistré."

# Rôle proposé au visiteur : identifiant du personnage (app/demo.py). Jamais un admin.
ROLES = {
    "directeur": "adjovi",
    "superviseur": "armand",
    "controleur": "carine",
    "agent": "codjo",
}

ENTREE = "/api/v1/auth/demo"
LECTURES = {"GET", "HEAD", "OPTIONS"}
# Le seul GET ouvert à ces rôles qui écrit dans la base : il laisse une trace.
EXPORT = re.compile(r"/soumissions/export\.xlsx/?$")


def demo_active() -> bool:
    return os.getenv("DEMO", "").strip() == "1"


def base_reservee() -> bool:
    return (engine.url.database or "").endswith("_demo")


def verifier_base():
    """Au démarrage : une vraie base ne doit jamais s'ouvrir sans mot de passe."""
    if demo_active() and not base_reservee():
        raise RuntimeError(
            "Avec DEMO=1, le nom de la base de DATABASE_URL doit finir par _demo."
        )


def _refusee(methode: str, chemin: str) -> bool:
    if methode == "POST" and chemin == ENTREE:
        return False
    return methode not in LECTURES or bool(EXPORT.search(chemin))


class LectureSeule:
    """Refuse toute écriture avant qu'elle n'atteigne une route, quel que soit le compte."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and demo_active() and _refusee(scope["method"], scope["path"]):
            refus = JSONResponse(status_code=403, content={"detail": RIEN_ENREGISTRE})
            return await refus(scope, receive, send)
        await self.app(scope, receive, send)
