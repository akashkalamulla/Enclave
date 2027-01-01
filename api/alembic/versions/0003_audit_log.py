"""The audit log: the tables "audit_event" and "audit_head", and the guard that keeps every entry for ever."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0003"
down_revision = "0002"


def upgrade() -> None:
    op.create_table(
        "audit_event",
        sa.Column("seq", sa.BigInteger(), autoincrement=False, nullable=False),
        sa.Column("format", sa.SmallInteger(), nullable=False),
        sa.Column("at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("actor", sa.Text(), nullable=False),
        sa.Column("result", sa.Text(), nullable=False),
        sa.Column("device", sa.Text(), nullable=True),
        sa.Column("ip", sa.Text(), nullable=True),
        sa.Column("country", sa.Text(), nullable=True),
        sa.Column("details", postgresql.JSONB(), nullable=False),
        sa.Column("prev_hash", sa.LargeBinary(), nullable=False),
        sa.Column("hash", sa.LargeBinary(), nullable=False),
        sa.PrimaryKeyConstraint("seq", name="audit_event_pkey"),
        sa.CheckConstraint("seq > 0", name=op.f("audit_event_from_one_check")),
        sa.CheckConstraint(
            "octet_length(prev_hash) = 32 AND octet_length(hash) = 32", name=op.f("audit_event_hashes_check")
        ),
    )
    op.create_table(
        "audit_head",
        sa.Column("seq", sa.BigInteger(), autoincrement=False, nullable=False),
        sa.Column("hash", sa.LargeBinary(), nullable=False),
        sa.PrimaryKeyConstraint("seq", name="audit_head_pkey"),
        sa.CheckConstraint("octet_length(hash) = 32", name=op.f("audit_head_hash_check")),
    )
    op.create_index("audit_head_only_one", "audit_head", [sa.text("(true)")], unique=True)
    op.execute("INSERT INTO audit_head (seq, hash) VALUES (0, decode(repeat('00', 32), 'hex'))")

    # The second guard. The rights below stop only the server, this one stops every role.
    # Once for each command and not for each row: only so it also sees TRUNCATE
    op.execute(
        """
        CREATE OR REPLACE FUNCTION keep_the_audit_log() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
          RAISE EXCEPTION 'The audit log stays as it is: % on % is refused', TG_OP, TG_TABLE_NAME
            USING ERRCODE = 'insufficient_privilege';
        END $$
        """
    )
    op.execute(
        "CREATE TRIGGER audit_event_guard BEFORE UPDATE OR DELETE OR TRUNCATE ON audit_event"
        " FOR EACH STATEMENT EXECUTE FUNCTION keep_the_audit_log()"
    )
    # This row moves on with every new entry, so here UPDATE must work
    op.execute(
        "CREATE TRIGGER audit_head_guard BEFORE DELETE OR TRUNCATE ON audit_head"
        " FOR EACH STATEMENT EXECUTE FUNCTION keep_the_audit_log()"
    )
    op.execute("GRANT SELECT, INSERT ON audit_event TO enclave_app")
    op.execute("GRANT SELECT, UPDATE (seq, hash) ON audit_head TO enclave_app")


def downgrade() -> None:
    op.execute(
        """
        DO $$
        BEGIN
          IF EXISTS (SELECT FROM audit_event) THEN
            RAISE EXCEPTION 'The audit log has entries, and they stay for ever: this step can not be undone';
          END IF;
        END $$
        """
    )
    op.drop_table("audit_head")
    op.drop_table("audit_event")
    op.execute("DROP FUNCTION keep_the_audit_log()")
