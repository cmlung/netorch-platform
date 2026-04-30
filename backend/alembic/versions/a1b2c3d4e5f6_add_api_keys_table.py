"""add_api_keys_table

Revision ID: a1b2c3d4e5f6
Revises: 8805eda4a30d
Create Date: 2025-11-20 10:20:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "a1b2c3d4e5f6"
down_revision: str | Sequence[str] | None = "8805eda4a30d"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Check if table already exists
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    tables = inspector.get_table_names()

    if "api_keys" not in tables:
        # Create api_keys table
        op.create_table(
            "api_keys",
            sa.Column("id", sa.UUID(), nullable=False),
            sa.Column(
                "service_name",
                sa.String(length=100),
                nullable=False,
                comment="Service name: solarwinds, infoblox, mist, meraki, etc.",
            ),
            sa.Column(
                "key_name",
                sa.String(length=255),
                nullable=False,
                comment="Name/identifier for this specific key",
            ),
            sa.Column(
                "encrypted_key_value",
                sa.LargeBinary(),
                nullable=False,
                comment="Fernet-encrypted API key value",
            ),
            sa.Column("description", sa.String(length=1000), nullable=True),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                server_default=sa.text("now()"),
                nullable=False,
            ),
            sa.Column(
                "updated_at",
                sa.DateTime(timezone=True),
                server_default=sa.text("now()"),
                nullable=False,
            ),
            sa.PrimaryKeyConstraint("id", name="api_keys_pkey"),
            sa.UniqueConstraint("service_name", "key_name", name="uq_apikey_service_keyname"),
        )

        # Create indexes
        op.create_index("ix_api_keys_id", "api_keys", ["id"])
        op.create_index("ix_api_keys_service_name", "api_keys", ["service_name"])
        op.create_index("ix_api_keys_key_name", "api_keys", ["key_name"])
    else:
        # Table already exists, just ensure indexes exist
        indexes = [idx["name"] for idx in inspector.get_indexes("api_keys")]

        if "ix_api_keys_id" not in indexes:
            op.create_index("ix_api_keys_id", "api_keys", ["id"])
        if "ix_api_keys_service_name" not in indexes:
            op.create_index("ix_api_keys_service_name", "api_keys", ["service_name"])
        if "ix_api_keys_key_name" not in indexes:
            op.create_index("ix_api_keys_key_name", "api_keys", ["key_name"])


def downgrade() -> None:
    # Check if table exists before dropping
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    tables = inspector.get_table_names()

    if "api_keys" in tables:
        # Drop indexes if they exist
        indexes = [idx["name"] for idx in inspector.get_indexes("api_keys")]

        if "ix_api_keys_key_name" in indexes:
            op.drop_index("ix_api_keys_key_name", table_name="api_keys")
        if "ix_api_keys_service_name" in indexes:
            op.drop_index("ix_api_keys_service_name", table_name="api_keys")
        if "ix_api_keys_id" in indexes:
            op.drop_index("ix_api_keys_id", table_name="api_keys")

        # Drop table
        op.drop_table("api_keys")
