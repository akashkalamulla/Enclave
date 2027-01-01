"""The alerts: what must be told, the ways to the owner, the switches, the deliveries, and the timed jobs."""

import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"


def upgrade() -> None:
    op.create_table(
        "alert",
        # No key to audit_event: with it, TRUNCATE on the log would fail with another error than the guard's
        sa.Column("audit_seq", sa.BigInteger(), autoincrement=False, nullable=False),
        sa.PrimaryKeyConstraint("audit_seq", name="alert_pkey"),
    )
    op.create_table(
        "alert_channel",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id", name="alert_channel_pkey"),
        sa.UniqueConstraint("kind", name="alert_channel_kind_key"),
    )
    op.create_table(
        "alert_rule",
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.PrimaryKeyConstraint("name", name="alert_rule_pkey"),
    )
    op.create_table(
        "alert_delivery",
        sa.Column("audit_seq", sa.BigInteger(), autoincrement=False, nullable=False),
        sa.Column("channel_id", sa.Uuid(), nullable=False),
        sa.Column("attempts", sa.Integer(), server_default="0", nullable=False),
        sa.Column("next_try_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("delivered_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("sent_as", sa.BigInteger(), nullable=True),
        sa.Column("latency_ms", sa.BigInteger(), nullable=True),
        sa.PrimaryKeyConstraint("audit_seq", "channel_id", name="alert_delivery_pkey"),
        sa.ForeignKeyConstraint(["audit_seq"], ["alert.audit_seq"], name="alert_delivery_audit_seq_fkey"),
        sa.ForeignKeyConstraint(["channel_id"], ["alert_channel.id"], name="alert_delivery_channel_id_fkey"),
        sa.CheckConstraint("attempts >= 0", name=op.f("alert_delivery_attempts_check")),
        sa.CheckConstraint(
            "num_nonnulls(delivered_at, sent_as, latency_ms) IN (0, 3)",
            name=op.f("alert_delivery_delivered_check"),
        ),
    )
    op.create_index(
        "alert_delivery_waiting",
        "alert_delivery",
        ["audit_seq"],
        postgresql_where=sa.text("delivered_at IS NULL"),
    )
    op.create_index("alert_delivery_delivered_at_idx", "alert_delivery", ["delivered_at"])
    op.create_table(
        "timed_job",
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("last_run_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("running_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("run", sa.BigInteger(), server_default="0", nullable=False),
        sa.Column("failures", sa.Integer(), server_default="0", nullable=False),
        sa.Column("next_try_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("name", name="timed_job_pkey"),
        sa.CheckConstraint("failures >= 0", name=op.f("timed_job_failures_check")),
    )
    op.add_column(
        "owner", sa.Column("alerts_seen_up_to", sa.BigInteger(), server_default="0", nullable=False)
    )
    # Everything is on at the start, as on the approved page
    op.execute("INSERT INTO alert_channel (kind, enabled) VALUES ('email', true)")
    op.execute("INSERT INTO alert_rule (name, enabled) VALUES ('sign_in', true), ('sign_in_failed', true)")

    op.execute("GRANT SELECT, INSERT ON alert TO enclave_app")
    op.execute("GRANT SELECT, UPDATE (verified_at) ON alert_channel TO enclave_app")
    op.execute("GRANT SELECT ON alert_rule TO enclave_app")
    op.execute(
        "GRANT SELECT, INSERT, UPDATE (attempts, next_try_at, delivered_at, sent_as, latency_ms)"
        " ON alert_delivery TO enclave_app"
    )
    op.execute(
        "GRANT SELECT, INSERT, UPDATE (last_run_at, running_until, run, failures, next_try_at)"
        " ON timed_job TO enclave_app"
    )


def downgrade() -> None:
    op.drop_column("owner", "alerts_seen_up_to")
    op.drop_table("timed_job")
    op.drop_table("alert_delivery")
    op.drop_table("alert_rule")
    op.drop_table("alert_channel")
    op.drop_table("alert")
