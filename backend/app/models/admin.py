# backend/app/models/admin.py
"""Trace des actions de l'admin et essais de connexion."""

from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, Text, func

from app.core.database import Base


class TraceAdmin(Base):
    """
    Qui, quand, quoi, sur quel compte ou quelle enquête. Les noms sont recopiés : la
    trace reste lisible après un renommage ou la suppression d'un compte.
    """

    __tablename__ = "trace_admin"

    id = Column(Integer, primary_key=True)
    fait_le = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    acteur_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    acteur = Column(String, nullable=False)
    action = Column(String, nullable=False)
    compte = Column(String, nullable=True)
    enquete = Column(String, nullable=True)
    detail = Column(Text, nullable=True)


class EssaiConnexion(Base):
    """Les essais ratés d'affilée, par identifiant, que le compte existe ou non."""

    __tablename__ = "essais_connexion"

    # Empreinte de l'identifiant et de l'appareil reconnu.
    cle = Column(String(64), primary_key=True)
    echecs = Column(Integer, nullable=False)
    dernier_le = Column(DateTime(timezone=True), nullable=False)
    attendre_jusqu_a = Column(DateTime(timezone=True), nullable=True)
