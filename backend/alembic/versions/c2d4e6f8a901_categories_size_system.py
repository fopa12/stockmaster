"""Catégories Kamershoes : système de tailles par catégorie

Revision ID: c2d4e6f8a901
Revises: a11b4928dfc7
"""
import sqlalchemy as sa
from alembic import op

revision = "c2d4e6f8a901"
down_revision = "a11b4928dfc7"   # ta migration "initial"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "categories",
        sa.Column("size_system", sa.String(length=10), nullable=False, server_default="none"),
    )


def downgrade() -> None:
    op.drop_column("categories", "size_system")
