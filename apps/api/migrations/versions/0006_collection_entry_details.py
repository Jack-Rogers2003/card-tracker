"""add quantity, variant, condition, and notes to collection entries

Revision ID: 0006
Revises: 0005
"""

import sqlalchemy as sa
from alembic import op

revision = "0006"
down_revision = "0005"


def upgrade() -> None:
    op.add_column(
        "collection_entries",
        sa.Column("quantity", sa.Integer(), nullable=False, server_default="1"),
    )
    op.add_column(
        "collection_entries",
        sa.Column("variant", sa.String(24), nullable=False, server_default="normal"),
    )
    op.add_column(
        "collection_entries",
        sa.Column("condition", sa.String(24), nullable=False, server_default="near_mint"),
    )
    op.add_column(
        "collection_entries",
        sa.Column("notes", sa.String(500), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("collection_entries", "notes")
    op.drop_column("collection_entries", "condition")
    op.drop_column("collection_entries", "variant")
    op.drop_column("collection_entries", "quantity")
