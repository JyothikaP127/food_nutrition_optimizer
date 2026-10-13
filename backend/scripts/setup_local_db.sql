-- One-time local PostgreSQL setup for Food Intelligence (development + test databases).
--
-- Run it yourself as the PostgreSQL superuser, from the project root (PowerShell):
--   & "C:\Program Files\PostgreSQL\18\bin\psql.exe" -h localhost -U postgres -d postgres -f backend\scripts\setup_local_db.sql
--
-- It is safe to re-run. It never drops or alters anything that already exists:
--   * creates the login role food_intelligence_app only if it is missing
--     (you type its password at a hidden prompt, so it never appears in files, logs or shell history)
--   * creates the databases food_intelligence and food_intelligence_test only if they are missing,
--     owned by that role, so the app and the tests never need superuser rights.

\set ON_ERROR_STOP on
\set app_role food_intelligence_app

SELECT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = :'app_role') AS role_exists \gset

\if :role_exists
  \echo 'Role food_intelligence_app already exists, left unchanged.'
\else
  SELECT format('CREATE ROLE %I LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE', :'app_role') \gexec
  \echo 'Created role food_intelligence_app. Choose its password (input is hidden):'
  \password :app_role
\endif

-- Create each database only if it does not exist yet.
SELECT format('CREATE DATABASE %I OWNER %I', db, :'app_role')
FROM unnest(ARRAY['food_intelligence', 'food_intelligence_test']) AS db
WHERE NOT EXISTS (SELECT 1 FROM pg_database WHERE datname = db) \gexec

\echo 'Current state:'
SELECT datname AS database, pg_get_userbyid(datdba) AS owner, pg_encoding_to_char(encoding) AS encoding
FROM pg_database
WHERE datname IN ('food_intelligence', 'food_intelligence_test')
ORDER BY datname;
