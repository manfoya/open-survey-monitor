# backend/app/models/quotas_enquetes.py
"""Quotas des enquêtes et objectifs de leurs membres."""

from sqlalchemy import (
    Boolean, CheckConstraint, Column, ForeignKey, ForeignKeyConstraint, Integer, String,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB

from app.core.database import Base


class QuotaEnquete(Base):
    __tablename__ = "quotas"
    __table_args__ = (
        UniqueConstraint("id", "enquete_id", name="uq_quotas_id_enquete"),
        ForeignKeyConstraint(
            ["createur_id", "enquete_id"], ["membres.id", "membres.enquete_id"],
            name="fk_quotas_createur_enquete",
        ),
    )

    id = Column(Integer, primary_key=True)
    enquete_id = Column(Integer, ForeignKey("enquetes.id"), nullable=False)
    description = Column(String, nullable=False)
    definition = Column(JSONB, nullable=False)
    est_actif = Column(Boolean, nullable=False, default=True, server_default="true")
    createur_id = Column(Integer, nullable=True)


class ObjectifQuota(Base):
    __tablename__ = "objectifs_quota"
    __table_args__ = (
        ForeignKeyConstraint(
            ["quota_id", "enquete_id"], ["quotas.id", "quotas.enquete_id"],
            name="fk_objectifs_quota_enquete",
        ),
        ForeignKeyConstraint(
            ["membre_id", "enquete_id"], ["membres.id", "membres.enquete_id"],
            name="fk_objectifs_membre_enquete",
        ),
        CheckConstraint("cible >= 0", name="ck_objectifs_cible"),
        UniqueConstraint("quota_id", "membre_id", name="uq_objectifs_quota_membre"),
    )

    id = Column(Integer, primary_key=True)
    enquete_id = Column(Integer, nullable=False)
    quota_id = Column(Integer, nullable=False)
    membre_id = Column(Integer, nullable=False)
    cible = Column(Integer, nullable=False)
