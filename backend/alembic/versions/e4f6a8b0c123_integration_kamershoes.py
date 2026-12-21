"""Intégration Kamershoes : commandes reçues du site et correspondances d'articles

Revision ID: e4f6a8b0c123
Revises: d3e5f7a9b012
"""
import sqlalchemy as sa
from alembic import op

revision = "e4f6a8b0c123"
down_revision = "d3e5f7a9b012"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "integration_mappings",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("source", sa.String(length=30), nullable=False),
        sa.Column("external_variant_id", sa.String(length=64), nullable=False),
        sa.Column("label", sa.String(length=200), nullable=False),
        sa.Column("variant_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["variant_id"], ["product_variants.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("source", "external_variant_id"),
    )
    op.create_table(
        "integration_events",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("source", sa.String(length=30), nullable=False),
        sa.Column("external_ref", sa.String(length=50), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("message", sa.Text(), nullable=True),
        sa.Column("sale_id", sa.Integer(), nullable=True),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["sale_id"], ["sales.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("source", "external_ref"),
    )
    op.create_index(op.f("ix_integration_events_status"), "integration_events", ["status"], unique=False)
    op.create_index(op.f("ix_integration_events_created_at"), "integration_events", ["created_at"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_integration_events_created_at"), table_name="integration_events")
    op.drop_index(op.f("ix_integration_events_status"), table_name="integration_events")
    op.drop_table("integration_events")
    op.drop_table("integration_mappings")
