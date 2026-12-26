-- Una base y un usuario para cada programa: n8n no puede tocar las facturas, ni nosotros los flujos.
-- Postgres lo corre una sola vez, cuando la base está vacía.
\getenv inbox_password INBOX_DB_PASSWORD
\getenv n8n_password N8N_DB_PASSWORD

CREATE ROLE inbox LOGIN PASSWORD :'inbox_password';
CREATE DATABASE inbox OWNER inbox;
REVOKE CONNECT ON DATABASE inbox FROM PUBLIC;

CREATE ROLE n8n LOGIN PASSWORD :'n8n_password';
CREATE DATABASE n8n OWNER n8n;
REVOKE CONNECT ON DATABASE n8n FROM PUBLIC;
