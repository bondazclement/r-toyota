"""Instruments M4 : bibliothèque, rendus, empreintes pgvector (SPEC §7, §4.8).

Revision ID: 0004
Revises: 0003
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import Vector

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None

EMBEDDING_DIM = 512
DESCRIPTOR_DIM = 112


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    op.create_table(
        "instruments",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("instrument_id", sa.String(200), nullable=False),
        sa.Column("name", sa.String(300), nullable=False),
        sa.Column("family", sa.String(120), nullable=False),
        sa.Column("license", sa.String(120), nullable=False),
        sa.Column("library", sa.String(120), nullable=False),
        sa.Column("engine", sa.String(20), nullable=False),
        sa.Column("source_kind", sa.String(16), nullable=False),
        sa.Column("source_path", sa.String(500), nullable=False),
        sa.Column("source_bank", sa.SmallInteger(), nullable=False),
        sa.Column("source_program", sa.SmallInteger(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("indexed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("embedding_centroid", Vector(EMBEDDING_DIM), nullable=True),
        sa.Column("descriptor_centroid", Vector(DESCRIPTOR_DIM), nullable=True),
        sa.UniqueConstraint("instrument_id"),
    )
    op.create_index("ix_instruments_instrument_id", "instruments", ["instrument_id"])
    op.create_index("ix_instruments_family", "instruments", ["family"])
    op.create_index("ix_instruments_library", "instruments", ["library"])
    # k-NN cosinus < 100 ms : index HNSW sur le centroïde (SPEC §4.8).
    op.execute(
        "CREATE INDEX ix_instruments_embedding_hnsw ON instruments "
        "USING hnsw (embedding_centroid vector_cosine_ops)"
    )

    op.create_table(
        "instrument_renders",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "instrument_pk",
            sa.Uuid(),
            sa.ForeignKey("instruments.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("pitch", sa.SmallInteger(), nullable=False),
        sa.Column("dynamic", sa.String(8), nullable=False),
        sa.Column("velocity", sa.SmallInteger(), nullable=False),
        sa.Column("renderer", sa.String(60), nullable=False),
        sa.UniqueConstraint("instrument_pk", "pitch", "dynamic", name="uq_renders_point"),
    )
    op.create_index("ix_instrument_renders_instrument_pk", "instrument_renders", ["instrument_pk"])

    op.create_table(
        "fingerprints",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "render_id",
            sa.Uuid(),
            sa.ForeignKey("instrument_renders.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("embedding_model", sa.String(60), nullable=False),
        sa.Column("embedding", Vector(EMBEDDING_DIM), nullable=False),
        sa.Column("descriptors", Vector(DESCRIPTOR_DIM), nullable=False),
        sa.UniqueConstraint("render_id"),
    )
    op.execute(
        "CREATE INDEX ix_fingerprints_embedding_hnsw ON fingerprints "
        "USING hnsw (embedding vector_cosine_ops)"
    )

    op.create_table(
        "corpus_stats",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("name", sa.String(60), nullable=False),
        sa.Column("sample_count", sa.Integer(), nullable=False),
        sa.Column("descriptor_mean", Vector(DESCRIPTOR_DIM), nullable=False),
        sa.Column("descriptor_std", Vector(DESCRIPTOR_DIM), nullable=False),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.UniqueConstraint("name"),
    )


def downgrade() -> None:
    op.drop_table("corpus_stats")
    op.drop_table("fingerprints")
    op.drop_table("instrument_renders")
    op.drop_table("instruments")
