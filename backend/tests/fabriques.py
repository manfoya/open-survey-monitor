"""Données fictives communes aux tests."""

from app.core.security import create_access_token, get_password_hash
from app.models.donnees import Soumission, VariableEnquete
from app.models.enquetes import Membre, Niveau, StatutEnquete, TypeSource
from app.models.users import User
from app.services import enquetes as regles

MOT_DE_PASSE = "Mot-de-passe-fictif-1"
# Calculée une seule fois : bcrypt est lent.
EMPREINTE = get_password_hash(MOT_DE_PASSE)


def compte(db, username, **champs):
    user = User(username=username, **{"password_hash": EMPREINTE, **champs})
    db.add(user)
    db.commit()
    return user


def entetes(user):
    return {"Authorization": f"Bearer {create_access_token(user.username, user.password_hash)}"}


def admin(db, username="admin.fictif"):
    return compte(db, username, est_admin=True)


ADMIN_URL = "/api/v1/admin/enquetes"


def enquete(db, niveaux=2, statut=StatutEnquete.preparation, nom="Enquête fictive"):
    """Enquête dont les positions 2 à `niveaux` n'ont aucun droit."""
    objet = regles.creer_enquete(db, nom=nom, type_source=TypeSource.cspro)
    for position in range(2, niveaux + 1):
        db.add(Niveau(enquete_id=objet.id, position=position, nom=f"Niveau {position}"))
    objet.statut = statut
    db.commit()
    return objet


def niveau(db, objet, position):
    return db.query(Niveau).filter_by(enquete_id=objet.id, position=position).one()


def membre(db, objet, username, position, chef=None, droits=None, code_agent=None):
    """Inscrit directement un membre ; crée son compte au besoin."""
    cible = niveau(db, objet, position)
    if droits is not None:
        cible.droits = droits
    user = db.query(User).filter_by(username=username).first() or compte(db, username)
    ligne = Membre(
        user_id=user.id, enquete_id=objet.id, niveau_id=cible.id,
        chef_id=chef.id if chef else None, code_agent=code_agent,
    )
    db.add(ligne)
    db.commit()
    return ligne


URL = "/api/v1/enquetes"


def url(objet, suite=""):
    return f"{URL}/{objet.id}{suite}"


def variable(db, objet, nom, fonction=None, **champs):
    ligne = VariableEnquete(
        enquete_id=objet.id, nom_source=nom, libelle=nom, type="texte", fonction=fonction, **champs
    )
    db.add(ligne)
    db.commit()
    return ligne


def soumission(db, objet, id_source, membre=None, **champs):
    ligne = Soumission(
        enquete_id=objet.id, id_source=id_source, membre_id=membre.id if membre else None,
        **{"reponses": {}, **champs},
    )
    db.add(ligne)
    db.commit()
    return ligne


def routes(routeur, prefixe=""):
    """(méthode, chemin) de toutes les routes, y compris celles des routeurs inclus."""
    for route in routeur.routes:
        if hasattr(route, "path"):
            for methode in route.methods:
                yield methode, prefixe + route.path
        else:
            yield from routes(route.original_router, prefixe + route.include_context.prefix)
