"""Ingestion M1 : audio_assets, stems, jobs, job_steps + colonnes tracks.

Revision ID: 0002
Revises: 0001
Create Date: 2026-07-19
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "tracks", sa.Column("original_filename", sa.String(300), nullable=False, server_default="")
    )
    op.add_column(
        "tracks", sa.Column("source_hash", sa.String(64), nullable=False, server_default="")
    )

    op.create_table(
        "audio_assets",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "track_id",
            sa.Uuid(),
            sa.ForeignKey("tracks.id", ondelete="CASCADE"),
            nullable=False,
            unique=True,
        ),
        sa.Column("blob_hash", sa.String(64), nullable=False),
        sa.Column("pcm_hash", sa.String(64), nullable=False),
        sa.Column("codec", sa.String(60), nullable=False),
        sa.Column("container", sa.String(120), nullable=False),
        sa.Column("duration_us", sa.BigInteger(), nullable=False),
        sa.Column("sample_rate", sa.Integer(), nullable=False),
        sa.Column("channels", sa.SmallInteger(), nullable=False),
        sa.Column("source_channels", sa.SmallInteger(), nullable=False),
        sa.Column("lufs_centi", sa.SmallInteger(), nullable=True),
        sa.Column("title", sa.String(300), nullable=False),
        sa.Column("artist", sa.String(300), nullable=False),
    )
    op.create_index("ix_audio_assets_pcm_hash", "audio_assets", ["pcm_hash"])

    op.create_table(
        "stems",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "track_id", sa.Uuid(), sa.ForeignKey("tracks.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("blob_hash", sa.String(64), nullable=False),
        sa.Column("present", sa.Boolean(), nullable=False),
        sa.Column("rms_centi_dbfs", sa.Integer(), nullable=False),
        sa.Column("separator", sa.String(60), nullable=False),
        sa.Column("cache_key", sa.String(200), nullable=False),
        sa.UniqueConstraint("track_id", "kind", name="uq_stems_track_kind"),
    )
    op.create_index("ix_stems_track_id", "stems", ["track_id"])
    op.create_index("ix_stems_cache_key", "stems", ["cache_key"])

    op.create_table(
        "jobs",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "track_id", sa.Uuid(), sa.ForeignKey("tracks.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("kind", sa.String(32), nullable=False),
        sa.Column("state", sa.String(16), nullable=False),
        sa.Column("error", sa.String(500), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    )
    op.create_index("ix_jobs_track_id", "jobs", ["track_id"])

    op.create_table(
        "job_steps",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "job_id", sa.Uuid(), sa.ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("position", sa.SmallInteger(), nullable=False),
        sa.Column("name", sa.String(32), nullable=False),
        sa.Column("state", sa.String(16), nullable=False),
        sa.Column("progress_permille", sa.SmallInteger(), nullable=False),
        sa.Column("message", sa.String(500), nullable=False),
        sa.Column("cache_key", sa.String(200), nullable=False),
        sa.Column("cached", sa.Boolean(), nullable=False),
        sa.UniqueConstraint("job_id", "name", name="uq_job_steps_job_name"),
    )
    op.create_index("ix_job_steps_job_id", "job_steps", ["job_id"])


def downgrade() -> None:
    op.drop_table("job_steps")
    op.drop_table("jobs")
    op.drop_table("stems")
    op.drop_table("audio_assets")
    op.drop_column("tracks", "source_hash")
    op.drop_column("tracks", "original_filename")
