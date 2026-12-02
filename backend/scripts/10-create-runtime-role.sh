#!/bin/sh
set -eu

if [ "$APP_DB_USER" = "$POSTGRES_USER" ]; then
    echo "APP_DB_USER must differ from the PostgreSQL bootstrap user." >&2
    exit 1
fi

psql \
    --username "$POSTGRES_USER" \
    --dbname "$POSTGRES_DB" \
    --set=ON_ERROR_STOP=1 \
    --set=app_user="$APP_DB_USER" \
    --set=app_password="$APP_DB_PASSWORD" \
    --set=bootstrap_user="$POSTGRES_USER" \
    --set=app_db="$POSTGRES_DB" <<'SQL'
SELECT EXISTS (
    SELECT 1
    FROM pg_database
    WHERE datdba = (SELECT oid FROM pg_roles WHERE rolname = :'app_user')
    UNION ALL
    SELECT 1
    FROM pg_namespace
    WHERE nspowner = (SELECT oid FROM pg_roles WHERE rolname = :'app_user')
      AND nspname NOT LIKE 'pg_%'
      AND nspname <> 'information_schema'
    UNION ALL
    SELECT 1
    FROM pg_class
    WHERE relowner = (SELECT oid FROM pg_roles WHERE rolname = :'app_user')
      AND relnamespace NOT IN (
          SELECT oid FROM pg_namespace
          WHERE nspname LIKE 'pg_%' OR nspname = 'information_schema'
      )
    UNION ALL
    SELECT 1
    FROM pg_proc
    WHERE proowner = (SELECT oid FROM pg_roles WHERE rolname = :'app_user')
      AND pronamespace NOT IN (
          SELECT oid FROM pg_namespace
          WHERE nspname LIKE 'pg_%' OR nspname = 'information_schema'
      )
) AS app_role_owns_objects
\gset

\if :app_role_owns_objects
\echo 'APP_DB_USER already owns database objects; refusing unsafe role conversion.'
\quit 1
\endif

SELECT format('CREATE ROLE %I LOGIN', :'app_user')
WHERE NOT EXISTS (
    SELECT 1 FROM pg_roles WHERE rolname = :'app_user'
)
\gexec

ALTER ROLE :"app_user"
    LOGIN PASSWORD :'app_password'
    NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT;

GRANT CONNECT ON DATABASE :"app_db" TO :"app_user";
\connect :app_db

GRANT USAGE ON SCHEMA public TO :"app_user";
GRANT SELECT, INSERT, UPDATE, DELETE
    ON ALL TABLES IN SCHEMA public TO :"app_user";
GRANT USAGE, SELECT, UPDATE
    ON ALL SEQUENCES IN SCHEMA public TO :"app_user";

ALTER DEFAULT PRIVILEGES FOR ROLE :"bootstrap_user" IN SCHEMA public
    GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO :"app_user";
ALTER DEFAULT PRIVILEGES FOR ROLE :"bootstrap_user" IN SCHEMA public
    GRANT USAGE, SELECT, UPDATE ON SEQUENCES TO :"app_user";
SQL
