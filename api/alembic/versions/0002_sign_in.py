"""Signing in: four columns for the owner, and the tables "session", "recovery_code" and "login_attempt"."""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"

# No DELETE anywhere, and only the columns that really change.
# So a burglar in the server can't make a session longer, and can't wipe out a trace
SERVER_MAY = {
    "session": "SELECT, INSERT, UPDATE (last_active_at, revoked_at)",
    "recovery_code": "SELECT, INSERT, UPDATE (used_at)",
    "login_attempt": "INSERT",
}


def upgrade() -> None:
    op.add_column("owner", sa.Column("setup_finished_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("owner", sa.Column("totp_secret_enc", sa.LargeBinary(), nullable=True))
    op.add_column("owner", sa.Column("totp_last_step", sa.BigInteger(), nullable=True))
    op.add_column(
        "owner", sa.Column("wrong_codes", sa.Integer(), server_default=sa.text("0"), nullable=False)
    )
    op.create_check_constraint(op.f("owner_wrong_codes_check"), "owner", "wrong_codes >= 0")

    op.create_table(
        "session",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("token_hash", sa.LargeBinary(), nullable=False),
        sa.Column("auth_method", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "last_active_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id", name="session_pkey"),
        sa.UniqueConstraint("token_hash", name="session_token_hash_key"),
        sa.CheckConstraint("octet_length(token_hash) = 32", name=op.f("session_token_hashed_check")),
    )
    op.create_table(
        "recovery_code",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("code_hash", sa.Text(), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id", name="recovery_code_pkey"),
        sa.UniqueConstraint("code_hash", name="recovery_code_code_hash_key"),
        sa.CheckConstraint(
            "starts_with(code_hash, '$argon2id$')", name=op.f("recovery_code_code_hashed_check")
        ),
    )
    op.create_table(
        "login_attempt",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("method", sa.Text(), nullable=False),
        sa.Column("result", sa.Text(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("id", name="login_attempt_pkey"),
    )
    for table, rights in SERVER_MAY.items():
        op.execute(f"GRANT {rights} ON {table} TO enclave_app")


def downgrade() -> None:
    for table in SERVER_MAY:
        op.drop_table(table)
    op.drop_constraint(op.f("owner_wrong_codes_check"), "owner")
    for column in ("wrong_codes", "totp_last_step", "totp_secret_enc", "setup_finished_at"):
        op.drop_column("owner", column)
