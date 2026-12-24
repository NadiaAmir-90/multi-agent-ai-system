\set ON_ERROR_STOP on
\getenv app_password STUDIO_DB_PASSWORD
CREATE EXTENSION IF NOT EXISTS vector;
SELECT 'CREATE ROLE studio LOGIN' WHERE NOT EXISTS (
    SELECT 1 FROM pg_roles WHERE rolname='studio'
) \gexec
ALTER ROLE studio PASSWORD :'app_password';
GRANT CONNECT ON DATABASE studio TO studio;
GRANT CREATE, USAGE ON SCHEMA public TO studio;
