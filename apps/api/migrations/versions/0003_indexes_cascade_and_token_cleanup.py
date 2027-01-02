"""add search indexes, cascade foreign keys, and token expiry index

Revision ID: 0003
Revises: 0002
"""

from alembic import op

revision = "0003"
down_revision = "0002"


def upgrade() -> None:
    dialect = op.get_bind().dialect.name
    op.create_index(
        "ix_cards_language_set_number",
        "cards",
        ["language", "set_id", "number"],
    )
    op.create_index(
        "ix_refresh_tokens_expires_at",
        "refresh_tokens",
        ["expires_at"],
    )
    if dialect == "postgresql":
        op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")
        op.execute(
            "CREATE INDEX IF NOT EXISTS ix_cards_name_trgm ON cards USING gin (name gin_trgm_ops)"
        )
        op.drop_constraint("refresh_tokens_user_id_fkey", "refresh_tokens", type_="foreignkey")
        op.create_foreign_key(
            "refresh_tokens_user_id_fkey",
            "refresh_tokens",
            "users",
            ["user_id"],
            ["id"],
            ondelete="CASCADE",
        )
        op.drop_constraint(
            "collection_entries_user_id_fkey", "collection_entries", type_="foreignkey"
        )
        op.create_foreign_key(
            "collection_entries_user_id_fkey",
            "collection_entries",
            "users",
            ["user_id"],
            ["id"],
            ondelete="CASCADE",
        )
        op.drop_constraint(
            "collection_entries_card_id_fkey", "collection_entries", type_="foreignkey"
        )
        op.create_foreign_key(
            "collection_entries_card_id_fkey",
            "collection_entries",
            "cards",
            ["card_id"],
            ["id"],
            ondelete="CASCADE",
        )
    else:
        with op.batch_alter_table("refresh_tokens") as batch_op:
            batch_op.create_foreign_key(
                "fk_refresh_tokens_user_id_users",
                "users",
                ["user_id"],
                ["id"],
                ondelete="CASCADE",
            )
        with op.batch_alter_table("collection_entries") as batch_op:
            batch_op.create_foreign_key(
                "fk_collection_entries_user_id_users",
                "users",
                ["user_id"],
                ["id"],
                ondelete="CASCADE",
            )
            batch_op.create_foreign_key(
                "fk_collection_entries_card_id_cards",
                "cards",
                ["card_id"],
                ["id"],
                ondelete="CASCADE",
            )


def downgrade() -> None:
    dialect = op.get_bind().dialect.name
    if dialect == "postgresql":
        op.execute("DROP INDEX IF EXISTS ix_cards_name_trgm")
        op.drop_constraint(
            "collection_entries_card_id_fkey", "collection_entries", type_="foreignkey"
        )
        op.create_foreign_key(
            "collection_entries_card_id_fkey",
            "collection_entries",
            "cards",
            ["card_id"],
            ["id"],
        )
        op.drop_constraint(
            "collection_entries_user_id_fkey", "collection_entries", type_="foreignkey"
        )
        op.create_foreign_key(
            "collection_entries_user_id_fkey",
            "collection_entries",
            "users",
            ["user_id"],
            ["id"],
        )
        op.drop_constraint("refresh_tokens_user_id_fkey", "refresh_tokens", type_="foreignkey")
        op.create_foreign_key(
            "refresh_tokens_user_id_fkey",
            "refresh_tokens",
            "users",
            ["user_id"],
            ["id"],
        )
    op.drop_index("ix_refresh_tokens_expires_at", table_name="refresh_tokens")
    op.drop_index("ix_cards_language_set_number", table_name="cards")
