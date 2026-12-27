# backend/app/models/messages_enquetes.py
"""Messages envoyés dans une enquête."""

import enum

from sqlalchemy import (
    Column, DateTime, Enum, ForeignKey, ForeignKeyConstraint, Index, Integer, String, Text,
    UniqueConstraint, func,
)
from sqlalchemy.orm import relationship

from app.core.database import Base


class CibleMessage(str, enum.Enum):
    tous = "tous"
    niveau = "niveau"
    membre = "membre"


class MessageEnquete(Base):
    __tablename__ = "messages"
    __table_args__ = (
        UniqueConstraint("id", "enquete_id", name="uq_messages_id_enquete"),
        ForeignKeyConstraint(
            ["expediteur_id", "enquete_id"], ["membres.id", "membres.enquete_id"],
            name="fk_messages_expediteur_enquete",
        ),
        Index("ix_messages_enquete_expediteur", "enquete_id", "expediteur_id"),
    )

    id = Column(Integer, primary_key=True)
    enquete_id = Column(Integer, ForeignKey("enquetes.id"), nullable=False)
    expediteur_id = Column(Integer, nullable=False)
    cible = Column(Enum(CibleMessage), nullable=False)
    # Le niveau ou le membre visé, et son nom tel qu'il était à l'envoi.
    cible_id = Column(Integer, nullable=True)
    cible_nom = Column(String, nullable=True)
    titre = Column(String, nullable=False)
    contenu = Column(Text, nullable=False)
    envoye_le = Column(DateTime(timezone=True), nullable=False, server_default=func.now())

    expediteur = relationship("Membre", viewonly=True)


class DestinataireMessage(Base):
    """Qui a reçu un message, figé à l'envoi."""

    __tablename__ = "messages_destinataires"
    __table_args__ = (
        ForeignKeyConstraint(
            ["message_id", "enquete_id"], ["messages.id", "messages.enquete_id"],
            name="fk_destinataires_message_enquete", ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["membre_id", "enquete_id"], ["membres.id", "membres.enquete_id"],
            name="fk_destinataires_membre_enquete",
        ),
        Index("ix_destinataires_membre", "membre_id"),
    )

    message_id = Column(Integer, primary_key=True)
    membre_id = Column(Integer, primary_key=True)
    enquete_id = Column(Integer, nullable=False)
