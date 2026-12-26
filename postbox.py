"""Manda facturas a la casilla de prueba y lee los avisos que mandó el circuito.

    python postbox.py send samples/invoice-01.pdf
    python postbox.py read

Es un correo de mentira que vive en Docker: nada sale de la compu.
"""

import argparse
import imaplib
import smtplib
from collections.abc import Mapping, Sequence
from email import message_from_bytes, policy
from email.message import EmailMessage
from email.utils import make_msgid
from pathlib import Path

from invoices.words import clean
from serve import settings

INVOICES, OFFICE = "invoices@desk.test", "office@desk.test"
SMTP, IMAP = ("127.0.0.1", 3025), ("127.0.0.1", 3143)


def letter(
    pdfs: Sequence[tuple[str, bytes]],
    subject: str = "Invoice",
    sender: str = "billing@supplier.test",
    mail_id: str | None = None,
) -> EmailMessage:
    """Un mail a la casilla de facturas, con sus adjuntos."""
    mail = EmailMessage()
    mail["From"], mail["To"], mail["Subject"] = sender, INVOICES, subject
    mail["Message-ID"] = mail_id or make_msgid(domain="supplier.test")
    mail.set_content("Please find our invoice attached.")
    for name, data in pdfs:
        mail.add_attachment(data, maintype="application", subtype="pdf", filename=name)
    return mail


def post(mail: EmailMessage) -> None:
    with smtplib.SMTP(*SMTP, timeout=20) as server:
        server.send_message(mail)


def received(values: Mapping[str, str], box: str = OFFICE) -> list[EmailMessage]:
    """Los mails de una casilla, del más viejo al más nuevo. No los marca como leídos."""
    with imaplib.IMAP4(*IMAP, timeout=20) as server:
        server.login(box, values["MAIL_PASSWORD"])
        server.select("INBOX", readonly=True)
        _, (places,) = server.search(None, "ALL")
        found = []
        for place in places.split():
            _, parts = server.fetch(place, "(BODY.PEEK[])")
            found.append(message_from_bytes(parts[0][1], policy=policy.default))
        return found


def visible(text: str) -> str:
    """El texto como está, pero sin órdenes para la terminal."""
    return "".join(letter if letter.isprintable() or letter == "\n" else " " for letter in text)


def main() -> None:
    parser = argparse.ArgumentParser(description="El correo de prueba del circuito.")
    actions = parser.add_subparsers(dest="action", required=True)
    send = actions.add_parser("send", help="manda un mail con uno o más PDF")
    send.add_argument("pdf", type=Path, nargs="+")
    send.add_argument("--subject", default="Invoice")
    send.add_argument("--from", dest="sender", default="billing@supplier.test")
    read = actions.add_parser("read", help="muestra los avisos que llegaron a la oficina")
    read.add_argument("--last", type=int, default=5, help="cuántos (de fábrica, 5)")
    args = parser.parse_args()
    try:
        if args.action == "send":
            pdfs = [(path.name, path.read_bytes()) for path in args.pdf]
            post(letter(pdfs, args.subject, args.sender))
            print(f"Mandé {len(pdfs)} PDF a {INVOICES}. En unos segundos llega el aviso.")
            return
        for mail in received(settings())[-args.last :]:
            print(f"=== {clean(mail['Subject'])}")
            print(visible(mail.get_content()), "\n")
    except (ConnectionError, TimeoutError, smtplib.SMTPServerDisconnected) as error:
        raise SystemExit("El correo no contesta. ¿Está prendido Docker?") from error


if __name__ == "__main__":
    main()
