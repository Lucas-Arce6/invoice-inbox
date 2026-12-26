"""La conciliación de cada día: lo que está en la casilla y nunca entró."""

import imaplib

import pytest
from test_p07_checks import SUPPLIER, TODAY
from test_p07_desk import PDF, WRONG_SUM, read_well

from invoices.desk import Desk, DeskConfig
from invoices.missed import Attached, MailboxConfig, MailboxError, attached, pdfs_in
from postbox import letter


class Box:
    """Una casilla de mentira, con lo que `imaplib` contestaría."""

    def __init__(self, *mails: bytes, broken: Exception | None = None):
        self.mails, self.broken, self.asked = mails, broken, []

    def __call__(self, host, port, timeout):
        if self.broken:
            raise self.broken
        return self

    def __enter__(self):
        return self

    def __exit__(self, *_):
        pass

    def login(self, user, password):
        self.asked.append((user, password))

    def select(self, box, readonly):
        assert readonly

    def uid(self, order, *args):
        if order == "SEARCH":
            return "OK", [b" ".join(b"%d" % n for n in range(1, len(self.mails) + 1))]
        assert order == "FETCH" and args[1] == "(BODY.PEEK[])"  # así no lo marca como leído
        mail = self.mails[int(args[0]) - 1]
        return "OK", [(b"1 (BODY[] {9}", mail), b")"] if mail else [None]


def found(*mails, **options):
    return list(attached(MailboxConfig(password="p"), Box(*mails, **options)))


def desk_with(store, box):
    store.add_supplier("setup", SUPPLIER)
    config = DeskConfig(today=TODAY)
    look = lambda: attached(MailboxConfig(), box)
    return Desk(store, read_well, "ai", lambda _: None, config, mailbox=look)


def test_every_pdf_of_every_mail():
    two = letter([("a.pdf", b"%PDF-a"), ("b.PDF", b"%PDF-b")], "Two", mail_id="<2@x.test>")
    got = found(bytes(two), bytes(letter([])), b"")
    assert got == [
        Attached(b"%PDF-a", "a.pdf", "<2@x.test>", "billing@supplier.test", "Two"),
        Attached(b"%PDF-b", "b.PDF", "<2@x.test>", "billing@supplier.test", "Two"),
    ]


def test_a_pdf_without_its_type_or_its_name():
    mail = letter([])
    del mail["Message-ID"]
    mail.add_attachment(b"%PDF-1", maintype="application", subtype="octet-stream", filename="x.pdf")
    mail.add_attachment(b"%PDF-2", maintype="application", subtype="pdf")
    got = pdfs_in(mail, "7")
    assert [(one.data, one.file_name) for one in got] == [
        (b"%PDF-1", "x.pdf"),
        (b"%PDF-2", "invoice.pdf"),
    ]
    assert {one.mail_id for one in got} == {"no-id-7"}


def test_garbage_from_a_stranger_does_not_stop_the_rest():
    good = bytes(letter([("a.pdf", b"%PDF-a")]))
    odd = (
        b'Content-Type: multipart/mixed; boundary="\xff\r\nSubject: =?x?q?\xff?=\r\n\r\n--\x00\r\n'
    )
    assert found(odd, b"\x00\xff" * 50, good)[-1].data == b"%PDF-a"


@pytest.mark.parametrize("error", [ConnectionRefusedError(), TimeoutError(), imaplib.IMAP4.error()])
def test_a_mailbox_that_does_not_answer(store, error):
    with pytest.raises(MailboxError):
        found(broken=error)
    checked = desk_with(store, Box(broken=error)).daily_check()
    assert checked["notify"] and "did not answer" in checked["notice"]["text"]


def test_what_n8n_lost_comes_in_and_is_told(store):
    mail = bytes(letter([("a.pdf", PDF), ("b.pdf", WRONG_SUM)], "Two", mail_id="<2@x.test>"))
    desk = desk_with(store, Box(mail))
    kept = desk.take_in(PDF, "a.pdf", "<2@x.test>", "billing@supplier.test", "Two")
    checked = desk.daily_check()
    assert checked["missed"] == 1 and checked["waiting"] == 2
    assert "never taken in until now: 1" in checked["notice"]["text"]
    (lost,) = [row for row in desk.rows(["waiting"]) if row["id"] != kept["id"]]
    assert lost["file_name"] == "b.pdf"
    assert desk.show(lost["id"])["history"][0]["who"] == "daily check"
    assert desk.daily_check()["missed"] == 0
    # Y si después alguien relanza esa ejecución en n8n, es el mismo caso.
    again = desk.take_in(WRONG_SUM, "b.pdf", "<2@x.test>", "billing@supplier.test", "Two")
    assert again["id"] == lost["id"]


def test_a_mail_that_cannot_be_opened_is_told(store):
    desk = desk_with(store, Box())
    desk._mailbox = lambda: [None]
    checked = desk.daily_check()
    assert checked["notify"] and "could not be opened" in checked["notice"]["text"]
