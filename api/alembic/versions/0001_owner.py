"""The table "owner"."""

import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None

# No DELETE: the server never removes the owner, so a burglar in the server can't either
SERVER_MAY = "SELECT, INSERT, UPDATE"


def upgrade() -> None:
    op.create_table(
        "owner",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("email", sa.Text(), nullable=False),
        sa.Column("password_hash", sa.Text(), nullable=False),
        sa.Column("must_change_password", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.PrimaryKeyConstraint("id", name="owner_pkey"),
        sa.CheckConstraint(
            "starts_with(password_hash, '$argon2id$')", name=op.f("owner_password_hashed_check")
        ),
    )
    # Every row has the same value in this index, so a second row never gets in
    op.create_index("owner_only_one", "owner", [sa.text("(true)")], unique=True)
    op.execute(f"GRANT {SERVER_MAY} ON owner TO enclave_app")


def downgrade() -> None:
    op.drop_table("owner")
