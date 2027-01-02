"""The lockouts (D39): how often an address has tried, what the log has said about it, one row for each
quarter of an hour in "login_attempt", and the one function that deletes old rows."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0005"
down_revision = "0004"


def upgrade() -> None:
    op.create_table(
        "ip_lockout",
        sa.Column("ip", sa.Text(), nullable=False),
        sa.Column("tries", sa.Integer(), server_default="0", nullable=False),
        sa.Column("locks", sa.Integer(), server_default="0", nullable=False),
        sa.Column("last_try_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("locked_until", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("ip", name="ip_lockout_pkey"),
        sa.CheckConstraint("tries >= 0 AND locks >= 0", name=op.f("ip_lockout_counts_check")),
    )
    op.create_table(
        "logged_ip",
        sa.Column("ip", sa.Text(), nullable=False),
        sa.Column("own_entry_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("blocked_entry_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("joint_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("ip", name="logged_ip_pkey"),
    )
    op.create_index(
        "logged_ip_own_entry_at_idx",
        "logged_ip",
        ["own_entry_at"],
        postgresql_where=sa.text("own_entry_at IS NOT NULL"),
    )
    op.create_table(
        "joint_entry",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("told_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("addresses", sa.Integer(), server_default="0", nullable=False),
        sa.Column("tries", sa.Integer(), server_default="0", nullable=False),
        sa.PrimaryKeyConstraint("id", name="joint_entry_pkey"),
        sa.CheckConstraint("addresses >= 0 AND tries >= 0", name=op.f("joint_entry_counts_check")),
    )
    op.create_index("joint_entry_only_one", "joint_entry", [sa.text("(true)")], unique=True)
    op.execute("INSERT INTO joint_entry DEFAULT VALUES")

    op.add_column("session", sa.Column("ip", sa.Text(), nullable=True))
    op.add_column(
        "owner",
        sa.Column(
            "wrong_code_times",
            postgresql.ARRAY(sa.DateTime(timezone=True)),
            server_default="{}",
            nullable=False,
        ),
    )
    op.create_check_constraint(
        op.f("owner_wrong_code_times_check"), "owner", "cardinality(wrong_code_times) <= 10"
    )
    _count_in_quarters_of_an_hour()

    op.execute(
        "GRANT SELECT, INSERT, UPDATE (tries, locks, last_try_at, locked_until) ON ip_lockout TO enclave_app"
    )
    op.execute(
        "GRANT SELECT, INSERT, UPDATE (own_entry_at, blocked_entry_at, joint_at, seen_at)"
        " ON logged_ip TO enclave_app"
    )
    op.execute("GRANT SELECT, UPDATE (told_at, addresses, tries) ON joint_entry TO enclave_app")
    op.execute("GRANT SELECT, UPDATE (tries) ON login_attempt TO enclave_app")

    # The only way to delete for the server, and it can't choose what goes. The function works with the
    # rights of the role that made it. So its search path is fixed: nobody can bring tables of their own.
    # It never looks at a time that the server may set back, like `revoked_at`.
    # Only so many rows in one step, because a command has 30 seconds. The answer: how many are gone.
    # MATERIALIZED: the old rows are chosen only once. Otherwise PostgreSQL may choose them again for each row
    # of the table, and then the limit does not hold. And without `enable_nestloop = off`, it may compare each
    # row with each other one. It does that when it believes that the table is nearly empty, as in the night
    # after a big one: 7 seconds for 10,001 rows, and not 20 milliseconds
    op.execute(
        """
        CREATE FUNCTION delete_old_rows() RETURNS bigint
        LANGUAGE sql SECURITY DEFINER
        SET search_path = pg_catalog, pg_temp
        SET enable_nestloop = off
        AS $$
          WITH old_attempts AS MATERIALIZED (
            SELECT id FROM public.login_attempt WHERE starts_at < now() - interval '90 days'
            LIMIT 10000 FOR UPDATE SKIP LOCKED
          ), old_sessions AS MATERIALIZED (
            SELECT id FROM public.session WHERE expires_at < now() - interval '90 days'
            LIMIT 10000 FOR UPDATE SKIP LOCKED
          ), old_lockouts AS MATERIALIZED (
            SELECT ip FROM public.ip_lockout
            WHERE last_try_at IS NULL OR last_try_at < now() - interval '2 days'
            LIMIT 10000 FOR UPDATE SKIP LOCKED
          ), old_logged AS MATERIALIZED (
            SELECT ip FROM public.logged_ip WHERE seen_at < now() - interval '2 days'
            LIMIT 10000 FOR UPDATE SKIP LOCKED
          ), attempts AS (
            DELETE FROM public.login_attempt WHERE id IN (SELECT id FROM old_attempts) RETURNING 1
          ), sessions AS (
            DELETE FROM public.session WHERE id IN (SELECT id FROM old_sessions) RETURNING 1
          ), lockouts AS (
            DELETE FROM public.ip_lockout WHERE ip IN (SELECT ip FROM old_lockouts) RETURNING 1
          ), logged AS (
            DELETE FROM public.logged_ip WHERE ip IN (SELECT ip FROM old_logged) RETURNING 1
          )
          SELECT (SELECT count(*) FROM attempts) + (SELECT count(*) FROM sessions)
            + (SELECT count(*) FROM lockouts) + (SELECT count(*) FROM logged)
        $$
        """
    )
    op.execute("REVOKE ALL ON FUNCTION delete_old_rows() FROM PUBLIC")
    op.execute("GRANT EXECUTE ON FUNCTION delete_old_rows() TO enclave_app")


def _count_in_quarters_of_an_hour() -> None:
    """One row for each try becomes one row for a quarter of an hour. No try gets lost."""
    op.alter_column("login_attempt", "created_at", new_column_name="starts_at", server_default=None)
    op.add_column("login_attempt", sa.Column("ip", sa.Text(), nullable=True))
    op.add_column("login_attempt", sa.Column("tries", sa.Integer(), server_default="1", nullable=False))
    op.execute(
        """
        WITH single AS (DELETE FROM login_attempt RETURNING *)
        INSERT INTO login_attempt (starts_at, method, result, reason, tries)
        SELECT date_bin('15 minutes', starts_at, 'epoch'), method, result, reason, count(*)
        FROM single GROUP BY 1, 2, 3, 4
        """
    )
    op.create_unique_constraint(
        "login_attempt_same_try",
        "login_attempt",
        ["starts_at", "ip", "method", "result", "reason"],
        postgresql_nulls_not_distinct=True,
    )
    op.create_check_constraint(op.f("login_attempt_tries_check"), "login_attempt", "tries > 0")


def downgrade() -> None:
    op.execute("DROP FUNCTION delete_old_rows()")

    op.execute("REVOKE SELECT ON login_attempt FROM enclave_app")
    op.drop_constraint("login_attempt_same_try", "login_attempt")
    op.execute(
        """
        WITH counted AS (DELETE FROM login_attempt RETURNING *)
        INSERT INTO login_attempt (starts_at, method, result, reason)
        SELECT starts_at, method, result, reason FROM counted, generate_series(1, tries)
        """
    )
    op.drop_constraint(op.f("login_attempt_tries_check"), "login_attempt")
    op.drop_column("login_attempt", "tries")
    op.drop_column("login_attempt", "ip")
    op.alter_column(
        "login_attempt", "starts_at", new_column_name="created_at", server_default=sa.text("now()")
    )

    op.drop_constraint(op.f("owner_wrong_code_times_check"), "owner")
    op.drop_column("owner", "wrong_code_times")
    op.drop_column("session", "ip")
    for table in ("joint_entry", "logged_ip", "ip_lockout"):
        op.drop_table(table)
