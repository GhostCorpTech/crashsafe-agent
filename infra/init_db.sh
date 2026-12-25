#!/bin/sh
set -eu
psql --no-psqlrc --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" -v ON_ERROR_STOP=1 <<'SQL'
\getenv app_secret APP_PASSWORD
CREATE ROLE app LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE PASSWORD :'app_secret';
REVOKE ALL ON DATABASE postgres FROM PUBLIC;
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
GRANT USAGE,CREATE ON SCHEMA public TO app;
SQL
if [ "$POSTGRES_DB" = gateway ]; then
    psql --no-psqlrc --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" -v ON_ERROR_STOP=1 <<'SQL'
\getenv observer_pw OBSERVER_PASSWORD
CREATE ROLE ledger_reader LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE PASSWORD :'observer_pw';
ALTER ROLE ledger_reader SET default_transaction_read_only = on;
GRANT USAGE ON SCHEMA public TO ledger_reader;
SQL
fi
