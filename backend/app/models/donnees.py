# backend/app/models/donnees.py
"""Variables, soumissions et synchros des enquêtes."""

import enum

from sqlalchemy import (
    Boolean, Column, Date, DateTime, Enum, Float, ForeignKey, ForeignKeyConstraint,
    Index, Integer, String, Text, UniqueConstraint, func, text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import relationship

from app.core.database import Base
from app.models import controles  # noqa: F401  (relation Soumission.controles)


class Fonction(str, enum.Enum):
    date = "date"
    debut = "debut"
    fin = "fin"
    latitude = "latitude"
    longitude = "longitude"
    agent = "agent"
    statut = "statut"


class TypeVariable(str, enum.Enum):
    texte = "texte"
    nombre = "nombre"
    liste = "liste"
    # La réponse est une liste de codes.
    choix_multiple = "choix_multiple"
    date = "date"
    heure = "heure"


class StatutSoumission(str, enum.Enum):
    complet = "complet"
    partiel = "partiel"
    refus = "refus"


class Validite(str, enum.Enum):
    valide = "valide"
    invalide = "invalide"
    a_evaluer = "a_evaluer"


class EtatSynchro(str, enum.Enum):
    en_attente = "en_attente"
    en_cours = "en_cours"
    reussie = "reussie"
    echec = "echec"


class OrigineSynchro(str, enum.Enum):
    manuelle = "manuelle"
    planifiee = "planifiee"


class VariableEnquete(Base):
    __tablename__ = "variables"
    __table_args__ = (
        UniqueConstraint("enquete_id", "nom_source", name="uq_variables_enquete_nom"),
        # Une fonction n'est portée que par une variable.
        Index(
            "uq_variables_enquete_fonction", "enquete_id", "fonction", unique=True,
            postgresql_where=text("fonction IS NOT NULL"),
        ),
    )

    id = Column(Integer, primary_key=True)
    enquete_id = Column(Integer, ForeignKey("enquetes.id"), nullable=False)
    nom_source = Column(String, nullable=False)
    libelle = Column(String, nullable=False)
    type = Column(String, nullable=False)
    fonction = Column(String, nullable=True)
    format_date = Column(String, nullable=True)
    valeurs_statut = Column(JSONB(none_as_null=True), nullable=True)
    absente_de_la_source = Column(Boolean, nullable=False, default=False, server_default="false")
    # Plusieurs réponses par questionnaire (ex. une ligne par membre du ménage).
    repetee = Column(Boolean, nullable=False, default=False, server_default="false")
    # Rang parmi les variables affichées en premier sur une fiche. Vide : pas choisie.
    rang_fiche = Column(Integer, nullable=True)
    # Place dans le questionnaire, d'après le dernier import.
    ordre = Column(Integer, nullable=False, default=0, server_default="0")

    modalites = relationship(
        "ModaliteEnquete", order_by="ModaliteEnquete.ordre", cascade="all, delete-orphan"
    )


class ModaliteEnquete(Base):
    __tablename__ = "modalites"
    __table_args__ = (
        UniqueConstraint("variable_id", "valeur", name="uq_modalites_variable_valeur"),
    )

    id = Column(Integer, primary_key=True)
    variable_id = Column(Integer, ForeignKey("variables.id", ondelete="CASCADE"), nullable=False)
    valeur = Column(String, nullable=False)
    libelle = Column(String, nullable=False)
    ordre = Column(Integer, nullable=False, default=0, server_default="0")


class Soumission(Base):
    __tablename__ = "soumissions"
    __table_args__ = (
        UniqueConstraint("enquete_id", "id_source", name="uq_soumissions_enquete_source"),
        ForeignKeyConstraint(
            ["membre_id", "enquete_id"], ["membres.id", "membres.enquete_id"],
            name="fk_soumissions_membre_enquete",
        ),
        Index("ix_soumissions_enquete_membre", "enquete_id", "membre_id"),
        Index("ix_soumissions_enquete_code", "enquete_id", "code_agent"),
    )

    id = Column(Integer, primary_key=True)
    enquete_id = Column(Integer, ForeignKey("enquetes.id"), nullable=False)
    id_source = Column(String, nullable=False)
    membre_id = Column(Integer, nullable=True)
    code_agent = Column(String, nullable=True)
    statut = Column(Enum(StatutSoumission), nullable=True)
    debut = Column(DateTime(timezone=True), nullable=True)
    fin = Column(DateTime(timezone=True), nullable=True)
    date_entretien = Column(Date, nullable=True)
    latitude = Column(Float, nullable=True)
    longitude = Column(Float, nullable=True)
    reponses = Column(JSONB, nullable=False)
    # Ce que dit la source ; le statut en découle avec les réponses.
    partielle = Column(Boolean, nullable=False, default=False, server_default="false")
    supprimee_le = Column(DateTime(timezone=True), nullable=True)
    # Vide si la soumission n'est pas complète ou a été supprimée.
    validite = Column(Enum(Validite), nullable=True)
    reponses_changees_depuis_rejet = Column(
        Boolean, nullable=False, default=False, server_default="false"
    )

    controles = relationship("Controle", order_by="Controle.type_regle", viewonly=True)
    evaluations = relationship("Evaluation", order_by="Evaluation.id", viewonly=True)


class ExportFiches(Base):
    """Trace d'un export : qui, quand, avec quels filtres et combien, jamais le contenu."""

    __tablename__ = "exports"
    __table_args__ = (
        ForeignKeyConstraint(
            ["membre_id", "enquete_id"], ["membres.id", "membres.enquete_id"],
            name="fk_exports_membre_enquete",
        ),
        Index("ix_exports_enquete", "enquete_id"),
    )

    id = Column(Integer, primary_key=True)
    enquete_id = Column(Integer, ForeignKey("enquetes.id"), nullable=False)
    membre_id = Column(Integer, nullable=False)
    fait_le = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    filtres = Column(JSONB, nullable=False)
    fiches = Column(Integer, nullable=False)

    membre = relationship("Membre", viewonly=True)


class Synchro(Base):
    __tablename__ = "synchros"
    __table_args__ = (
        Index(
            "uq_synchros_enquete_active", "enquete_id", unique=True,
            postgresql_where=text("etat IN ('en_attente', 'en_cours')"),
        ),
    )

    id = Column(Integer, primary_key=True)
    enquete_id = Column(Integer, ForeignKey("enquetes.id"), nullable=False)
    origine = Column(Enum(OrigineSynchro), nullable=False)
    etat = Column(
        Enum(EtatSynchro), nullable=False,
        default=EtatSynchro.en_attente, server_default=EtatSynchro.en_attente.value,
    )
    demandee_le = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    demandee_par = Column(Integer, ForeignKey("users.id"), nullable=True)
    debut = Column(DateTime(timezone=True), nullable=True)
    fin = Column(DateTime(timezone=True), nullable=True)
    lues = Column(Integer, nullable=False, default=0, server_default="0")
    ajoutees = Column(Integer, nullable=False, default=0, server_default="0")
    modifiees = Column(Integer, nullable=False, default=0, server_default="0")
    supprimees = Column(Integer, nullable=False, default=0, server_default="0")
    # Nombre de lignes lues qui révèlent un réglage à corriger.
    statuts_non_declares = Column(Integer, nullable=False, default=0, server_default="0")
    codes_inconnus = Column(Integer, nullable=False, default=0, server_default="0")
    dates_illisibles = Column(Integer, nullable=False, default=0, server_default="0")
    gps_illisibles = Column(Integer, nullable=False, default=0, server_default="0")
    caracteres_nuls = Column(Integer, nullable=False, default=0, server_default="0")
    # Questionnaires que la source n'a pas su lire, et les 20 premiers avec leur raison.
    illisibles = Column(Integer, nullable=False, default=0, server_default="0")
    fiches_illisibles = Column(JSONB, nullable=False, default=list, server_default="[]")
    erreur = Column(Text, nullable=True)
    # Nombre de suppressions accepté à la demande, et nombre refusé à l'échec.
    suppressions_acceptees = Column(Integer, nullable=True)
    suppressions_refusees = Column(Integer, nullable=True)
