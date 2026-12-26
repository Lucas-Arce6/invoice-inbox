"""Lo que hay en la casilla, para compararlo una vez por día con lo que entró.

Hace falta porque n8n puede perder un mail sin enterarse: lo marca como leído antes de anotar que lo
tiene, y si justo ahí no le contesta su base, nadie lo recuerda. Es como conciliar con el banco: se mira
la otra lista, y lo que falta aparece. Solo lee: no marca, no mueve y no borra nada.
"""

import imaplib
import logging
import time
from collections.abc import Iterator
from dataclasses import dataclass
from email import message_from_bytes, policy
from email.message import EmailMessage
from typing import NamedTuple

log = logging.getLogger("inbox")


@dataclass(frozen=True)
class MailboxConfig:
    host: str = "127.0.0.1"
    port: int = 3143
    user: str = "invoices@desk.test"
    password: str = ""
    days: int = 14  # hasta cuándo mirar para atrás: alcanza para unas vacaciones de la oficina
    timeout: float = 30


class Attached(NamedTuple):
    """Un PDF que vino en un mail."""

    data: bytes
    file_name: str
    mail_id: str
    sender: str
    subject: str


class MailboxError(Exception):
    """La casilla no contestó como se esperaba."""


def pdfs_in(mail: EmailMessage, number: str) -> list[Attached]:
    """Los PDF de un mail. `number` lo nombra si no trae identificación propia."""
    mail_id = str(mail["Message-ID"] or "").strip() or f"no-id-{number}"
    found = []
    for part in mail.walk():
        name = part.get_filename() or ""
        is_pdf = part.get_content_type() == "application/pdf" or name.lower().endswith(".pdf")
        if is_pdf and (data := part.get_payload(decode=True)):
            sender, subject = str(mail["From"] or ""), str(mail["Subject"] or "")
            found.append(Attached(data, name or "invoice.pdf", mail_id, sender, subject))
    return found


def attached(config: MailboxConfig, connect=imaplib.IMAP4) -> Iterator[Attached | None]:
    """Los PDF de los últimos días, de a uno. `None` es un mail que no se pudo abrir."""
    since = imaplib.Time2Internaldate(time.time() - config.days * 86400)[1:12].strip()
    try:
        with connect(config.host, config.port, timeout=config.timeout) as server:
            server.login(config.user, config.password)
            server.select("INBOX", readonly=True)
            _, (numbers,) = server.uid("SEARCH", "SINCE", since)
            for number in (numbers or b"").split():
                _, parts = server.uid("FETCH", number.decode(), "(BODY.PEEK[])")
                if not parts or parts[0] is None:
                    continue  # la borraron recién
                try:
                    yield from pdfs_in(
                        message_from_bytes(parts[0][1], policy=policy.default), number.decode()
                    )
                except (ValueError, LookupError, TypeError, AttributeError):  # lo armó un extraño
                    log.exception("No pude abrir el mail %s", number.decode())
                    yield None
    except (OSError, imaplib.IMAP4.error) as error:
        raise MailboxError(str(error)) from error
