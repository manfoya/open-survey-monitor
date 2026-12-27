# backend/app/models/enquetes.py

import enum

from sqlalchemy import (
    Boolean, CheckConstraint, Column, DateTime, Enum, ForeignKey,
    ForeignKeyConstraint, Index, Integer, String, Text, UniqueConstraint, text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import relationship

from app.core.database import Base

FUSEAU_PAR_DEFAUT = "Africa/Porto-Novo"
NIVEAUX_MIN = 2
NIVEAUX_MAX = 5


class StatutEnquete(str, enum.Enum):
    preparation = "preparation"
    active = "active"
    terminee = "terminee"


class TypeSource(str, enum.Enum):
    cspro = "cspro"
    kobo = "kobo"


class Droit(str, enum.Enum):
    collecter = "collecter"
    voir_details_controles = "voir_details_controles"
    evaluer_soumissions = "evaluer_soumissions"
    valider_invalides = "valider_invalides"
    rejeter_valides = "rejeter_valides"
    gerer_membres = "gerer_membres"
    gerer_quotas = "gerer_quotas"
    gerer_zones = "gerer_zones"
    gerer_regles = "gerer_regles"
    envoyer_messages = "envoyer_messages"
    exporter_fiches = "exporter_fiches"


TOUS_LES_DROITS = [droit.value for droit in Droit]

# Tels que l'interface les écrit : un message ne donne jamais le nom technique.
NOMS_DROITS = {
    Droit.collecter: "Collecter des fiches",
    Droit.voir_details_controles: "Voir le détail des contrôles",
    Droit.evaluer_soumissions: "Évaluer les fiches",
    Droit.valider_invalides: "Valider une fiche invalide",
    Droit.rejeter_valides: "Rejeter une fiche valide",
    Droit.gerer_membres: "Gérer les membres",
    Droit.gerer_quotas: "Gérer les quotas",
    Droit.gerer_zones: "Gérer les zones",
    Droit.gerer_regles: "Gérer les règles et variables",
    Droit.envoyer_messages: "Envoyer des messages",
    Droit.exporter_fiches: "Exporter les fiches",
}


def nom_du_droit(droit: Droit) -> str:
    return f"« {NOMS_DROITS[droit]} »"


class Enquete(Base):
    __tablename__ = "enquetes"
    __table_args__ = (
        CheckConstraint("synchro_intervalle_minutes >= 15", name="ck_enquetes_intervalle"),
    )

    id = Column(Integer, primary_key=True)
    nom = Column(String, nullable=False)
    statut = Column(
        Enum(StatutEnquete), nullable=False,
        default=StatutEnquete.preparation, server_default=StatutEnquete.preparation.value,
    )
    fuseau_horaire = Column(
        String, nullable=False, default=FUSEAU_PAR_DEFAUT, server_default=FUSEAU_PAR_DEFAUT
    )
    type_source = Column(Enum(TypeSource), nullable=False)
    config_source = Column(JSONB(none_as_null=True), nullable=True)
    # Chiffré avec SOURCE_SECRET_KEY, jamais renvoyé par l'API.
    secret_source = Column(Text, nullable=True)
    synchro_intervalle_minutes = Column(Integer, nullable=True)

    niveaux = relationship("Niveau", order_by="Niveau.position", viewonly=True)


class Niveau(Base):
    __tablename__ = "niveaux"
    __table_args__ = (
        # Différée : la renumérotation passe par des doublons temporaires.
        UniqueConstraint(
            "enquete_id", "position", name="uq_niveaux_enquete_position",
            deferrable=True, initially="DEFERRED",
        ),
        UniqueConstraint("id", "enquete_id", name="uq_niveaux_id_enquete"),
        CheckConstraint(
            f"position BETWEEN 1 AND {NIVEAUX_MAX}", name="ck_niveaux_position"
        ),
    )

    id = Column(Integer, primary_key=True)
    enquete_id = Column(Integer, ForeignKey("enquetes.id"), nullable=False)
    position = Column(Integer, nullable=False)
    nom = Column(String, nullable=False)
    droits = Column(ARRAY(String), nullable=False, default=list, server_default="{}")
    multi_enquetes = Column(Boolean, nullable=False, default=False, server_default="false")


class Membre(Base):
    __tablename__ = "membres"
    __table_args__ = (
        UniqueConstraint("user_id", "enquete_id", name="uq_membres_user_enquete"),
        UniqueConstraint("enquete_id", "code_agent", name="uq_membres_enquete_code_agent"),
        UniqueConstraint("id", "enquete_id", name="uq_membres_id_enquete"),
        # Les clés composées interdisent un niveau ou un chef d'une autre enquête.
        ForeignKeyConstraint(
            ["niveau_id", "enquete_id"], ["niveaux.id", "niveaux.enquete_id"],
            name="fk_membres_niveau_enquete",
        ),
        ForeignKeyConstraint(
            ["chef_id", "enquete_id"], ["membres.id", "membres.enquete_id"],
            name="fk_membres_chef_enquete",
        ),
        # Seul le responsable principal n'a pas de chef.
        Index(
            "uq_membres_responsable_actif", "enquete_id", unique=True,
            postgresql_where=text("chef_id IS NULL AND retire_le IS NULL"),
        ),
    )

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    enquete_id = Column(Integer, ForeignKey("enquetes.id"), nullable=False)
    niveau_id = Column(Integer, nullable=False)
    chef_id = Column(Integer, nullable=True)
    code_agent = Column(String, nullable=True)
    retire_le = Column(DateTime(timezone=True), nullable=True)

    user = relationship("User")
    enquete = relationship("Enquete", viewonly=True)
    niveau = relationship("Niveau", viewonly=True)
