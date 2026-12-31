#!/usr/bin/env bash
# Makes the two roles of the database and says what they may do. The service "db-roles" runs it at every start.
# It can run again and again: a new password in a secret file works after the next start.
#
# enclave_migrate  makes and changes tables. Only the migrations use it.
# enclave_app      the server. It can't make or change a table. What it may do with the rows of a table
#                  is written in the migration that makes the table.
set -euo pipefail

stop() {
  echo "$1" >&2
  exit 1
}

missing=()
for name in postgres_password db_app_url db_migrate_url; do
  # Docker makes an empty folder when a secret file is missing
  [[ -f /run/secrets/$name && -s /run/secrets/$name ]] || missing+=("secrets/$name")
done
((${#missing[@]} == 0)) || stop "Missing or empty: ${missing[*]}. How to make them is in secrets/README.md"

# The password out of the address of a role. Only signs that mean nothing special in an address or in SQL
password_of() {
  local file=/run/secrets/$1 role=$2 address
  address=$(tr -d '\r\n' <"$file") || stop "Can't read secrets/$1. Run: docker compose down, and then start again"
  [[ $address =~ ^postgresql\+asyncpg://$role:([A-Za-z0-9._~-]+)@postgres:5432/enclave$ ]] ||
    stop "secrets/$1 must look like postgresql+asyncpg://$role:PASSWORD@postgres:5432/enclave, and the password may have only letters, digits and . _ ~ -"
  echo "${BASH_REMATCH[1]}"
}
app_password=$(password_of db_app_url enclave_app)
migrate_password=$(password_of db_migrate_url enclave_migrate)

# psql reads the admin password from a file in memory. As an argument or a variable, other programs could see it
export PGPASSFILE=/tmp/pgpass
(umask 077 && printf 'postgres:5432:*:enclave:%s\n' "$(sed 's/[\\:]/\\&/g' /run/secrets/postgres_password)" >"$PGPASSFILE")

run_sql() {
  psql --no-psqlrc --quiet --set ON_ERROR_STOP=1 --host postgres --username enclave --dbname "$1"
}

run_sql enclave <<SQL
SELECT format('CREATE ROLE %I', name) FROM unnest(ARRAY['enclave_app', 'enclave_migrate']) AS name
WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname = name) \gexec
ALTER ROLE enclave_app
  LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS PASSWORD '$app_password';
ALTER ROLE enclave_migrate
  LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS PASSWORD '$migrate_password';
-- By itself, PostgreSQL lets every role into every database
REVOKE ALL ON DATABASE postgres, template1 FROM PUBLIC;
SQL

databases=(enclave)
if [[ ${ENCLAVE_TEST_DB:-} == yes ]]; then
  databases+=(enclave_test)
  run_sql enclave <<'SQL'
SELECT 'CREATE DATABASE enclave_test' WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'enclave_test') \gexec
SQL
fi

for database in "${databases[@]}"; do
  run_sql "$database" <<SQL
BEGIN;
REVOKE ALL ON DATABASE $database FROM PUBLIC, enclave_app, enclave_migrate;
GRANT CONNECT ON DATABASE $database TO enclave_app, enclave_migrate;
REVOKE ALL ON SCHEMA public FROM PUBLIC, enclave_app, enclave_migrate;
GRANT USAGE ON SCHEMA public TO enclave_app;
GRANT USAGE, CREATE ON SCHEMA public TO enclave_migrate;
COMMIT;
SQL
done

echo "The roles are ready in: ${databases[*]}"
