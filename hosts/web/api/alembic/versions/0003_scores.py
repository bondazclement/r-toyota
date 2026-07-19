"""Partitions M2 : table scores (blobs .orph / MusicXML / MIDI / JSON).

Revision ID: 0003
Revises: 0002
Create Date: 2026-07-19
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "scores",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "track_id",
            sa.Uuid(),
            sa.ForeignKey("tracks.id", ondelete="CASCADE"),
            nullable=False,
            unique=True,
        ),
        sa.Column("orph_hash", sa.String(64), nullable=False),
        sa.Column("musicxml_hash", sa.String(64), nullable=False),
        sa.Column("midi_hash", sa.String(64), nullable=False),
        sa.Column("json_hash", sa.String(64), nullable=False),
        sa.Column("tempo_bpm", sa.Float(), nullable=False),
        sa.Column("note_count", sa.Integer(), nullable=False),
        sa.Column("generator", sa.String(60), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("scores")
