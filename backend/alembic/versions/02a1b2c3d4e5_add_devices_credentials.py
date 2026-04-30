"""Add devices, credentials, and device_groups models

Revision ID: 02_add_devices_credentials
Revises: 3503cf3d8433
Create Date: 2025-11-13 00:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "02a1b2c3d4e5"
down_revision: str | Sequence[str] | None = "3503cf3d8433"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    # Create device_groups table first (no dependencies)
    op.create_table(
        "device_groups",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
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
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_device_groups_id"), "device_groups", ["id"], unique=False)
    op.create_index(op.f("ix_device_groups_name"), "device_groups", ["name"], unique=True)

    # Create devices table
    op.create_table(
        "devices",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("hostname", sa.String(length=255), nullable=False),
        sa.Column("ip_address", sa.String(length=45), nullable=False),
        sa.Column(
            "device_type",
            sa.String(length=50),
            nullable=False,
            comment="Device type: cisco, arista, meraki, infoblox, mist, solarwinds, bind, etc.",
        ),
        sa.Column("vendor", sa.String(length=100), nullable=False),
        sa.Column("location", sa.String(length=255), nullable=True),
        sa.Column(
            "tags", sa.JSON(), nullable=True, comment="List of tags for device categorization"
        ),
        sa.Column("metadata", sa.JSON(), nullable=True, comment="Additional device information"),
        sa.Column("is_active", sa.Boolean(), nullable=False),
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
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_devices_device_type"), "devices", ["device_type"], unique=False)
    op.create_index(op.f("ix_devices_hostname"), "devices", ["hostname"], unique=False)
    op.create_index(op.f("ix_devices_id"), "devices", ["id"], unique=False)
    op.create_index(op.f("ix_devices_ip_address"), "devices", ["ip_address"], unique=False)
    op.create_index(op.f("ix_devices_location"), "devices", ["location"], unique=False)
    op.create_index(op.f("ix_devices_vendor"), "devices", ["vendor"], unique=False)

    # Create credentials table
    op.create_table(
        "credentials",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column(
            "credential_type",
            sa.String(length=50),
            nullable=False,
            comment="Type: ssh_password, ssh_key, api_token, username_password, etc.",
        ),
        sa.Column("username", sa.String(length=255), nullable=True),
        sa.Column(
            "encrypted_password",
            sa.LargeBinary(),
            nullable=True,
            comment="Fernet-encrypted password",
        ),
        sa.Column(
            "encrypted_ssh_key",
            sa.LargeBinary(),
            nullable=True,
            comment="Fernet-encrypted SSH private key",
        ),
        sa.Column(
            "encrypted_api_token",
            sa.LargeBinary(),
            nullable=True,
            comment="Fernet-encrypted API token",
        ),
        sa.Column(
            "metadata", sa.JSON(), nullable=True, comment="Additional credential information"
        ),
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
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_credentials_credential_type"), "credentials", ["credential_type"], unique=False
    )
    op.create_index(op.f("ix_credentials_id"), "credentials", ["id"], unique=False)
    op.create_index(op.f("ix_credentials_name"), "credentials", ["name"], unique=False)

    # Create association tables
    op.create_table(
        "device_credentials",
        sa.Column("device_id", sa.Uuid(), nullable=False),
        sa.Column("credential_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(["credential_id"], ["credentials.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["device_id"], ["devices.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("device_id", "credential_id"),
    )

    op.create_table(
        "device_group_members",
        sa.Column("device_id", sa.Uuid(), nullable=False),
        sa.Column("group_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(["device_id"], ["devices.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["group_id"], ["device_groups.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("device_id", "group_id"),
    )

    op.create_table(
        "group_credentials",
        sa.Column("group_id", sa.Uuid(), nullable=False),
        sa.Column("credential_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(["credential_id"], ["credentials.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["group_id"], ["device_groups.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("group_id", "credential_id"),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("group_credentials")
    op.drop_table("device_group_members")
    op.drop_table("device_credentials")
    op.drop_index(op.f("ix_credentials_name"), table_name="credentials")
    op.drop_index(op.f("ix_credentials_id"), table_name="credentials")
    op.drop_index(op.f("ix_credentials_credential_type"), table_name="credentials")
    op.drop_table("credentials")
    op.drop_index(op.f("ix_devices_vendor"), table_name="devices")
    op.drop_index(op.f("ix_devices_location"), table_name="devices")
    op.drop_index(op.f("ix_devices_ip_address"), table_name="devices")
    op.drop_index(op.f("ix_devices_id"), table_name="devices")
    op.drop_index(op.f("ix_devices_hostname"), table_name="devices")
    op.drop_index(op.f("ix_devices_device_type"), table_name="devices")
    op.drop_table("devices")
    op.drop_index(op.f("ix_device_groups_name"), table_name="device_groups")
    op.drop_index(op.f("ix_device_groups_id"), table_name="device_groups")
    op.drop_table("device_groups")
