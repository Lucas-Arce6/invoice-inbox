"""Prende la API: recibe las facturas que trae n8n, las lee, las controla y espera la firma.

    python serve.py --reader ai

Este es el modo con placa: la API corre acá, con el modelo, y lo demás en Docker (ver el README). En el
otro modo, `docker compose up` corre este mismo programa con las lecturas grabadas.
"""

import argparse
import logging
import os
from collections.abc import Mapping
from datetime import date
from functools import partial
from pathlib import Path

import uvicorn
from sqlalchemy import URL

from invoices.app import create_app
from invoices.desk import Desk, DeskConfig
from invoices.exams import load_suppliers
from invoices.hook import n8n_caller
from invoices.missed import MailboxConfig, attached
from invoices.readers import READERS, SAMPLES, Later, open_one
from invoices.store import Store

KEYS = Path(__file__).parent / ".env"
PAGE = Path(__file__).parent / "web" / "dist"  # la arma `npm run build`, en web/
log = logging.getLogger("inbox")


def settings(path: Path = KEYS) -> dict[str, str]:
    """Las claves del archivo. Lo que diga el entorno manda: así se le pasan adentro de Docker."""
    lines = path.read_text("utf-8").splitlines() if path.exists() else []
    pairs = (line.split("=", 1) for line in lines if "=" in line and not line.startswith("#"))
    return {name.strip(): value.strip() for name, value in pairs} | dict(os.environ)


def database(values: Mapping[str, str]) -> URL:
    return URL.create(
        "postgresql+psycopg",
        username="inbox",
        password=values["INBOX_DB_PASSWORD"],
        host=values.get("DB_HOST", "127.0.0.1"),
        port=int(values.get("DB_PORT", "54320")),
        database="inbox",
    )


def mailbox(values: Mapping[str, str]) -> MailboxConfig:
    host, port = values.get("MAIL_HOST", "127.0.0.1"), int(values.get("MAIL_PORT", "3143"))
    return MailboxConfig(host, port, password=values.get("MAIL_PASSWORD", ""))


def stop(error: BaseException) -> None:
    """Sin lector no tiene sentido seguir: cada factura terminaría en un formulario vacío."""
    log.error("No pude preparar el lector: %s", error)
    os._exit(1)


def main() -> None:
    values = settings()
    parser = argparse.ArgumentParser(description="La API de la bandeja de facturas.")
    parser.add_argument("--reader", choices=READERS, default=values.get("READER", "ai"))
    parser.add_argument(
        "--today",
        type=date.fromisoformat,
        default=values.get("TODAY") or None,
        help="una fecha fija en vez de la de hoy, para las facturas de muestra",
    )
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8070)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    if "INBOX_API_KEY" not in values:
        raise SystemExit("Faltan las claves: corré antes make_keys.py.")

    store = Store(database(values))
    if not store.suppliers():
        for supplier in load_suppliers(SAMPLES / "suppliers.json"):
            store.add_supplier("setup", supplier)
    reader = Later(partial(open_one, args.reader, store), stop)
    hook = values.get("HOOK_URL", "http://127.0.0.1:5678/webhook/invoice-approved")
    desk = Desk(
        store,
        reader,
        args.reader,
        n8n_caller(hook, values["HOOK_KEY"], store),
        DeskConfig(today=args.today),
        mailbox=lambda: attached(mailbox(values)),
    )
    reader.then(lambda: log.info("Lector listo. Quedaban %s sin leer.", desk.catch_up()))
    app = create_app(desk, values["INBOX_API_KEY"], lambda: reader.ready, page=PAGE)
    uvicorn.run(app, host=args.host, port=args.port, log_level="info", access_log=False)


if __name__ == "__main__":
    main()
