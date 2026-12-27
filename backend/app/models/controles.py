# backend/app/models/controles.py
"""Règles de contrôle, résultats, évaluations manuelles, zones et affectations."""

import enum

from sqlalchemy import (
    Boolean, Column, Date, DateTime, Enum, Float, ForeignKey, ForeignKeyConstraint,
    Index, Integer, String, Text, UniqueConstraint, func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import relationship

from app.core.database import Base


class TypeRegle(str, enum.Enum):
    duree_minimale = "duree_minimale"
    heures_travail = "heures_travail"
    jours_interdits = "jours_interdits"
    gps = "gps"
    max_par_jour = "max_par_jour"
    doublon = "doublon"


class Resultat(str, enum.Enum):
    reussi = "reussi"
    echoue = "echoue"
    a_evaluer = "a_evaluer"


class Decision(str, enum.Enum):
    validee = "validee"
    rejetee = "rejetee"


class Regle(Base):
    __tablename__ = "regles"
    __table_args__ = (UniqueConstraint("enquete_id", "type", name="uq_regles_enquete_type"),)

    id = Column(Integer, primary_key=True)
    enquete_id = Column(Integer, ForeignKey("enquetes.id"), nullable=False)
    type = Column(String, nullable=False)
    active = Column(Boolean, nullable=False, default=False, server_default="false")
    parametres = Column(JSONB, nullable=False, default=dict, server_default="{}")


class Controle(Base):
    __tablename__ = "controles"
    __table_args__ = (
        UniqueConstraint("soumission_id", "type_regle", name="uq_controles_soumission_regle"),
    )

    id = Column(Integer, primary_key=True)
    soumission_id = Column(Integer, ForeignKey("soumissions.id"), nullable=False)
    type_regle = Column(String, nullable=False)
    resultat = Column(Enum(Resultat), nullable=False)
    valeur = Column(JSONB(none_as_null=True), nullable=True)


class Evaluation(Base):
    """Une décision humaine. Les lignes ne sont ni modifiées ni effacées."""

    __tablename__ = "evaluations"
    __table_args__ = (Index("ix_evaluations_soumission", "soumission_id"),)

    id = Column(Integer, primary_key=True)
    soumission_id = Column(Integer, ForeignKey("soumissions.id"), nullable=False)
    membre_id = Column(Integer, ForeignKey("membres.id"), nullable=False)
    decision = Column(Enum(Decision), nullable=False)
    motif = Column(Text, nullable=True)
    decide_le = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    # Au moment de la décision : problèmes acceptés [[règle, résultat]] et réponses.
    problemes = Column(JSONB, nullable=False)
    reponses_empreinte = Column(String, nullable=False)

    membre = relationship("Membre")


class ZoneEnquete(Base):
    __tablename__ = "zones"
    __table_args__ = (UniqueConstraint("id", "enquete_id", name="uq_zones_id_enquete"),)

    id = Column(Integer, primary_key=True)
    enquete_id = Column(Integer, ForeignKey("enquetes.id"), nullable=False)
    nom = Column(String, nullable=False)
    latitude = Column(Float, nullable=False)
    longitude = Column(Float, nullable=False)
    rayon_metres = Column(Integer, nullable=False)


class AffectationZone(Base):
    __tablename__ = "affectations"
    __table_args__ = (
        ForeignKeyConstraint(
            ["zone_id", "enquete_id"], ["zones.id", "zones.enquete_id"],
            name="fk_affectations_zone_enquete",
        ),
        ForeignKeyConstraint(
            ["membre_id", "enquete_id"], ["membres.id", "membres.enquete_id"],
            name="fk_affectations_membre_enquete",
        ),
    )

    id = Column(Integer, primary_key=True)
    enquete_id = Column(Integer, nullable=False)
    zone_id = Column(Integer, nullable=False)
    membre_id = Column(Integer, nullable=False)
    date_debut = Column(Date, nullable=True)
    date_fin = Column(Date, nullable=True)
    est_active = Column(Boolean, nullable=False, default=True, server_default="true")
