#!/bin/sh
set -eu
[ -s /snapshot/airvest.dump ] || { echo 'Missing snapshot/airvest.dump; run export-snapshot.ps1 first' >&2; exit 1; }
pg_restore --exit-on-error --no-owner --no-privileges -U "$POSTGRES_USER" -d "$POSTGRES_DB" /snapshot/airvest.dump
psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" -v reader_password="$AIRVEST_READER_PASSWORD" <<'SQL'
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
CREATE ROLE airvest_reader LOGIN PASSWORD :'reader_password';
GRANT CONNECT ON DATABASE airport_db TO airvest_reader;
GRANT USAGE ON SCHEMA public TO airvest_reader;
GRANT SELECT ON ALL TABLES IN SCHEMA public TO airvest_reader;
ALTER ROLE airvest_reader SET default_transaction_read_only = on;
ALTER ROLE airvest_reader SET statement_timeout = '10s';
SQL
