"""Los programas de la terminal: el correo de prueba y la bandeja."""

import pytest
from fastapi.testclient import TestClient
from test_p07_app import client, desk, send  # noqa: F401 (son fixtures)
from test_p07_desk import WRONG_SUM

from inbox import corrections, options, run
from postbox import INVOICES, letter, visible


def say(client: TestClient, *words: str) -> str:  # noqa: F811
    return run(options().parse_args(words), client)


def test_a_letter_carries_its_invoices():
    mail = letter([("a.pdf", b"%PDF-a"), ("b.pdf", b"%PDF-b")], "Two", mail_id="<1@x.test>")
    assert (mail["To"], mail["Subject"], mail["Message-ID"]) == (INVOICES, "Two", "<1@x.test>")
    files = [(part.get_filename(), part.get_content()) for part in mail.iter_attachments()]
    assert files == [("a.pdf", b"%PDF-a"), ("b.pdf", b"%PDF-b")]
    assert letter([])["Message-ID"] != letter([])["Message-ID"]


def test_what_a_stranger_writes_cannot_drive_the_terminal():
    assert visible("total\x1b[2J 1\r\n\u202e2\tx") == "total [2J 1 \n 2 x"


def test_corrections():
    given = ["total=1.234,56", "taxes=10", "taxes=20", "due="]
    assert corrections(given) == {"total": "1.234,56", "taxes": ["10", "20"], "due": None}
    assert corrections(["taxes="]) == {"taxes": []}
    for wrong in ("total", "price=1"):
        with pytest.raises(SystemExit, match="No entiendo"):
            corrections([wrong])


def test_look_correct_and_sign(client):  # noqa: F811
    number = str(send(client, WRONG_SUM).json()["id"])
    assert "1 waiting" in say(client)
    assert "waiting" in say(client, "show", number)
    with pytest.raises(SystemExit, match="controles que no pasaron.*adds_up"):
        say(client, "approve", number, "--by", "Ana")
    fix = ("--set", "taxes=12.000,00", "--confirm", "in_the_text")
    assert "approved" in say(client, "approve", number, "--by", "Ana", *fix)
    with pytest.raises(SystemExit, match="Ya está decidida"):
        say(client, "reject", number, "--by", "Ana", "--reason", "no")


def test_reject_and_unknown_people(client):  # noqa: F811
    number = str(send(client).json()["id"])
    with pytest.raises(SystemExit, match="no está en la lista"):
        say(client, "approve", number, "--by", "Nadie")
    assert "rejected" in say(client, "reject", number, "--by", "Bruno", "--reason", "not ours")
    with pytest.raises(SystemExit, match="reason: .*500"):
        say(client, "reject", number, "--by", "Bruno", "--reason", "x" * 501)
    with pytest.raises(SystemExit, match="No existe"):
        say(client, "show", "99")


def test_suppliers(client):  # noqa: F811
    card = ("--name", "Nueva S.A.", "--tax-id", "30-55555555-5", "--currency", "ARS")
    assert "dado de alta" in say(client, "add-supplier", "--by", "Ana", *card)
    with pytest.raises(SystemExit, match="Ya hay un proveedor"):
        say(client, "add-supplier", "--by", "Ana", *card)
    account = ("--account", "0000000100000000001236")
    assert "cuenta cambiada" in say(client, "change-account", "1", "--by", "Ana", *account)
