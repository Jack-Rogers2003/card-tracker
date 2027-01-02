"""add sets metadata table

Revision ID: 0004
Revises: 0003
"""

import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"


def upgrade() -> None:
    op.create_table(
        "sets",
        sa.Column("id", sa.String(80), primary_key=True),
        sa.Column("external_id", sa.String(64), nullable=False),
        sa.Column("language", sa.String(8), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("series", sa.String(120), nullable=True),
        sa.Column("release_date", sa.String(32), nullable=True),
    )
    op.create_index("ix_sets_external_id", "sets", ["external_id"])
    op.create_index("ix_sets_language", "sets", ["language"])
    op.create_index("ix_sets_language_release_date", "sets", ["language", "release_date"])


def downgrade() -> None:
    op.drop_index("ix_sets_language_release_date", table_name="sets")
    op.drop_index("ix_sets_language", table_name="sets")
    op.drop_index("ix_sets_external_id", table_name="sets")
    op.drop_table("sets")
