"""Trace des exports

Revision ID: a3d8b6c4e172
Revises: f5c9a1e7b304
Create Date: 2026-12-27

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = 'a3d8b6c4e172'
down_revision: Union[str, Sequence[str], None] = 'f5c9a1e7b304'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "exports",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("enquete_id", sa.Integer(), sa.ForeignKey("enquetes.id"), nullable=False),
        sa.Column("membre_id", sa.Integer(), nullable=False),
        sa.Column(
            "fait_le", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("filtres", postgresql.JSONB(), nullable=False),
        sa.Column("fiches", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["membre_id", "enquete_id"], ["membres.id", "membres.enquete_id"],
            name="fk_exports_membre_enquete",
        ),
    )
    op.create_index("ix_exports_enquete", "exports", ["enquete_id"])


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("exports")
