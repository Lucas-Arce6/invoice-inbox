#!/bin/sh
# Prende n8n con su usuario ya creado. n8n no acepta la contraseña así nomás: pide su huella (bcrypt).
set -eu
N8N_INSTANCE_OWNER_PASSWORD_HASH=$(node -e '
  const dir = "/usr/local/lib/node_modules/n8n/node_modules/";
  const bcrypt = require(require.resolve("bcryptjs", {paths: [dir + ".pnpm/node_modules", dir]}));
  console.log(bcrypt.hashSync(process.env.N8N_PASSWORD, 10));
')
export N8N_INSTANCE_OWNER_PASSWORD_HASH
exec n8n
