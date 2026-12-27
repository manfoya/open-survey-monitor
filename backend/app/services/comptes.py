# backend/app/services/comptes.py
"""Règles des comptes : identifiant, admins actifs, suppression."""

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import Base
from app.models.users import User


def par_identifiant(db: Session, identifiant: str):
    """Sans tenir compte des majuscules : les identifiants sont enregistrés en minuscules."""
    return db.query(User).filter(User.username == identifiant.lower()).first()


def verrouiller_admins(db: Session, acteur: User):
    """
    Avant de désactiver ou supprimer un autre admin. Deux admins qui le font l'un à
    l'autre passent à la suite : le second n'est plus actif et se voit refuser. Comme
    personne ne le fait à son propre compte, il reste toujours un admin actif.
    """
    actifs = (
        db.query(User.id)
        .filter(User.est_admin, User.est_actif)
        .order_by(User.id)
        .with_for_update()
        .all()
    )
    if acteur.id not in [ligne.id for ligne in actifs]:
        raise HTTPException(status_code=403, detail="Votre compte n'est plus actif.")


def ayant_servi(db: Session, ids: list) -> set:
    """Les comptes qu'une ligne de la base désigne : ils ne se suppriment pas."""
    servi = set(db.scalars(
        select(User.id).where(User.id.in_(ids), User.anterieur_historique)
    ))
    # Toutes les clés étrangères vers users, pour n'en oublier aucune.
    for table in Base.metadata.sorted_tables:
        for colonne in table.columns:
            if any(c.column.table is User.__table__ for c in colonne.foreign_keys):
                servi.update(db.scalars(select(colonne).where(colonne.in_(ids)).distinct()))
    return servi
