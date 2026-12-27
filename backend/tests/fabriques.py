"""Données fictives communes aux tests."""

from app.core.security import create_access_token, get_password_hash
from app.models.users import User

MOT_DE_PASSE = "Mot-de-passe-fictif-1"
# Calculée une seule fois : bcrypt est lent.
EMPREINTE = get_password_hash(MOT_DE_PASSE)


def compte(db, username, **champs):
    user = User(username=username, password_hash=EMPREINTE, **champs)
    db.add(user)
    db.commit()
    return user


def entetes(user):
    return {"Authorization": f"Bearer {create_access_token(user.username)}"}


def admin(db, username="admin.fictif"):
    return compte(db, username, est_admin=True)
