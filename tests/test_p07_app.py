"""La ventanilla: quién puede pedir qué, y un caso entero de punta a punta por la API."""

import httpx
import pytest
from fastapi.testclient import TestClient
from test_p07_checks import OTHER, SUPPLIER, TODAY
from test_p07_desk import PDF, WRONG_SUM, read_well
from test_p07_erp import SAVED

from invoices import app as window
from invoices.app import create_app
from invoices.desk import Desk, DeskConfig
from invoices.hook import n8n_caller

KEY = "k" * 24
N8N = {"X-Api-Key": KEY}


@pytest.fixture
def desk(store):
    for supplier in (SUPPLIER, OTHER):
        store.add_supplier("setup", supplier)
    sent = []
    made = Desk(store, read_well, "ai", sent.append, DeskConfig(today=TODAY))
    made.sent = sent
    return made


@pytest.fixture
def client(desk):
    return TestClient(create_app(desk, KEY), base_url="http://127.0.0.1:8070")


def send(client, data=PDF, mail_id="<1@supplier.test>", headers=N8N, **form):
    form = {"mail_id": mail_id, "sender": "billing@supplier.test", "subject": "Invoice"} | form
    files = {"file": ("invoice.pdf", data, "application/pdf")}
    return client.post("/api/invoices", data=form, files=files, headers=headers)


def test_from_the_mail_to_the_accounting_program(client, desk):
    taken = send(client).json()
    case = f"/api/invoices/{taken['id']}"
    assert taken["state"] == "waiting" and taken["notify"]
    assert client.post(f"{case}/noticed", headers=N8N).status_code == 200
    assert not send(client).json()["notify"]

    shown = client.get(case).json()
    assert client.get("/api/invoices", params={"state": "waiting"}).json()[0]["id"] == taken["id"]
    signed = client.post(f"{case}/approve", json={"by": "Ana", "version": shown["version"]})
    assert signed.json()["state"] == "approved" and signed.json()["final"]["total"] == "121000.00"
    assert desk.sent == [taken["id"]]

    assert client.get(f"{case}/entry", headers=N8N).json()["go"]
    loaded = client.post(f"{case}/loaded", json=SAVED | {"socid": 4}, headers=N8N)
    assert loaded.json() == {"id": taken["id"], "state": "loaded"}
    assert client.post("/api/daily-check", headers=N8N).json()["notify"] is False


def test_corrections_and_refusals_say_why(client):
    case = f"/api/invoices/{send(client, WRONG_SUM).json()['id']}"
    body = {"by": "Ana", "version": 1}
    plain = client.post(f"{case}/approve", json=body)
    assert plain.status_code == 422
    assert plain.json() == {"detail": "unconfirmed", "rules": ["adds_up"]}
    fix = body | {"values": {"taxes": ["12.000,00"]}, "confirmed": ["in_the_text"]}
    assert client.post(f"{case}/approve", json=fix).json()["final"]["taxes"] == ["12000.00"]
    assert client.post(f"{case}/reject", json=body | {"reason": "no"}).status_code == 409
    assert client.get("/api/invoices/99").status_code == 404


@pytest.mark.parametrize("headers", [{}, {"X-Api-Key": "otra"}, {"X-Api-Key": KEY[:-1]}])
def test_only_n8n_has_the_key(client, headers):
    assert send(client, headers=headers).status_code == 401
    for method, path in (
        ("POST", "/api/invoices/1/noticed"),
        ("GET", "/api/invoices/1/entry"),
        ("POST", "/api/invoices/1/loaded"),
        ("POST", "/api/daily-check"),
    ):
        answer = client.request(
            method, path, json=SAVED if "loaded" in path else None, headers=headers
        )
        assert answer.status_code == 401, path


def test_a_short_key_is_refused(desk):
    with pytest.raises(ValueError):
        create_app(desk, "")


def test_other_sites_cannot_use_it(client, desk):
    """Una página cualquiera, abierta en la misma compu, intenta firmar en lugar de la persona."""
    path = f"/api/invoices/{send(client).json()['id']}/approve"
    body = {"by": "Ana", "version": 1}
    evil = client.post(path, json=body, headers={"Origin": "https://evil.test"})
    assert evil.status_code == 403
    # sin decir que es JSON, el navegador no le pregunta a nadie antes de mandarlo
    sneaky = client.post(
        path, content='{"by":"Ana","version":1}', headers={"Content-Type": "text/plain"}
    )
    assert sneaky.status_code == 422
    # un nombre que apunta a esta compu
    assert client.get("/api/invoices", headers={"Host": "evil.test"}).status_code == 400
    assert desk.sent == []
    assert client.post(path, json=body, headers={"Origin": "http://127.0.0.1:8070"}).is_success


def test_a_huge_file_is_not_read(client, monkeypatch):
    assert send(client, b"x" * (window.MAX_BODY + 1)).status_code == 413
    # uno pasado del tope del PDF sí abre un caso: que la mire una persona
    big = send(client, b"x" * 10_000_001).json()
    assert "over 10 MB" in big["notice"]["text"]


def test_the_pdf_comes_back_only_as_a_pdf(client):
    case_id = send(client, b"<script>alert(1)</script>").json()["id"]
    answer = client.get(f"/api/invoices/{case_id}/pdf")
    assert answer.content == b"<script>alert(1)</script>"
    assert answer.headers["content-type"] == "application/pdf"
    assert answer.headers["x-content-type-options"] == "nosniff"
    assert client.get("/api/invoices/99/pdf").status_code == 404


def test_as_text(client):
    case_id = send(client, WRONG_SUM).json()["id"]
    text = client.get(f"/invoices/{case_id}").text
    assert "121000.00" in text and "billing@supplier.test" in text
    assert "1 waiting" in client.get("/").text and str(case_id) in client.get("/invoices").text


def test_strange_mail_data_is_accepted(client):
    """Lo que no se puede guardar tal cual no puede hacer que se pierda la factura."""
    answer = send(client, mail_id="<" + "x" * 5000 + "\0>", sender="a\0b", subject="s" * 9000)
    assert answer.status_code == 200
    assert client.get(f"/api/invoices/{answer.json()['id']}").json()["sender"] == "a b"


@pytest.mark.parametrize("bad", ["a\0b", "a\nb", " ", "x" * 200])
def test_odd_corrections_are_refused(client, bad):
    case_id = send(client).json()["id"]
    body = {"by": "Ana", "version": 1, "values": {"supplier": bad}}
    assert client.post(f"/api/invoices/{case_id}/approve", json=body).status_code == 422


def test_suppliers(client):
    card = {"by": "Ana", "name": "Nueva S.A.", "tax_id": "30-00000099-1", "currency": "USD"}
    made = client.post("/api/suppliers", json=card)
    assert made.status_code == 201
    assert client.post("/api/suppliers", json=card).json() == {"detail": "supplier_exists"}
    assert client.post("/api/suppliers", json=card | {"currency": "GBP"}).status_code == 422
    path = f"/api/suppliers/{made.json()['id']}/account"
    assert client.post(path, json={"by": "Ana", "account": "123"}).is_success
    assert client.get("/api/suppliers").json()[-1]["account"] == "123"


# --- El llamado a n8n -------------------------------------------------------------------------


def test_n8n_is_told_with_its_key(store):
    asked = []

    def answer(request):
        asked.append((request.headers["x-api-key"], request.content))
        return httpx.Response(500 if len(asked) == 1 else 200)

    fire = n8n_caller(
        "http://n8n/hook",
        "clave",
        store,
        httpx.Client(transport=httpx.MockTransport(answer)),
        (0, 0),
    )
    fire(7).join(5)
    assert asked == [("clave", b'{"id":7}')] * 2


def test_if_n8n_is_down_it_is_written_down(client, desk, store):
    def down(request):
        raise httpx.ConnectError("apagado")

    case_id = send(client).json()["id"]
    http = httpx.Client(transport=httpx.MockTransport(down))
    n8n_caller("http://n8n/hook", "clave", store, http, (0, 0))(case_id).join(5)
    assert desk.show(case_id)["history"][-1]["what"] == "n8n_did_not_answer"
