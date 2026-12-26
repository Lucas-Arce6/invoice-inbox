#!/bin/sh
# Le carga a n8n las claves y los flujos de `flows/`, y los pone a trabajar. Corre en cada arranque.
#
# Manda lo que está en los archivos. Si alguien cambió un flujo en la pantalla y no lo exportó con
# export_flows.py, antes de pisarlo queda una copia en /home/node/.n8n/before-setup.
set -eu
umask 077
before=/home/node/.n8n/before-setup/$(date +%Y%m%d-%H%M%S)
mkdir -p "$before"
n8n export:workflow --backup --output="$before/" >/dev/null 2>&1 || true

keys=$(mktemp)
trap 'rm -f "$keys"' EXIT
node -e '
  const {MAIL_PASSWORD, INBOX_API_KEY, HOOK_KEY, ERP_API_KEY} = process.env;
  const header = (id, name, header, value) =>
    ({id, name, type: "httpHeaderAuth", data: {name: header, value}});
  console.log(JSON.stringify([
    {id: "inboxMailIn00001", name: "Invoices mailbox", type: "imap", data: {
      user: "invoices@desk.test", password: MAIL_PASSWORD, host: "mail", port: 3143,
      secure: false, allowUnauthorizedCerts: false}},
    {id: "inboxMailOut0001", name: "Outgoing mail", type: "smtp", data: {
      user: "office@desk.test", password: MAIL_PASSWORD, host: "mail", port: 3025,
      secure: false, disableStartTls: true}},
    header("inboxApiKey00001", "Inbox API", "X-Api-Key", INBOX_API_KEY),
    header("inboxHookKey0001", "Webhook key", "X-Api-Key", HOOK_KEY),
    header("inboxErpKey00001", "Dolibarr API", "DOLAPIKEY", ERP_API_KEY),
  ]));
' > "$keys"
n8n import:credentials --input="$keys"
n8n import:workflow --separate --input=/flows
for flow in /flows/*.json; do
  n8n publish:workflow --id="$(node -p 'require(process.argv[1]).id' "$flow")"
done
echo "Flujos cargados."
