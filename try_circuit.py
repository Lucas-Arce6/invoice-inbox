"""Prueba el circuito de verdad: manda mails, firma, apaga piezas a propósito y mira qué quedó.

    READER=rules docker compose up -d --build --wait     (en invoice-inbox)
    python try_circuit.py
    python try_circuit.py --only good outage_erp

Tarda unos siete minutos, casi todos esperando a que n8n agote sus reintentos. Las facturas son
nuevas en cada corrida, así que se puede repetir sin borrar nada; por eso no sirve el lector grabado,
que solo conoce las de `samples/`. No corre con los tests de siempre, porque pide Docker.
"""

import argparse
import imaplib
import random
import subprocess
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from email.message import EmailMessage
from email.utils import make_msgid
from pathlib import Path

import httpx

from inbox import REMINDER
from invoices.factory import PRACTICE_LAYOUTS, Drawn, draw, invent
from postbox import IMAP, INVOICES, letter, post, received
from serve import settings

HERE = Path(__file__).parent
PARTS: dict[str, Callable[["Circuit"], None]] = {}


def part(work: Callable[["Circuit"], None]) -> Callable[["Circuit"], None]:
    PARTS[work.__name__] = work
    return work


def expect(ok: object, what: str) -> None:
    if not ok:
        raise AssertionError(what)


class Circuit:
    """Las manos: el correo, la API, Dolibarr y n8n, cada uno con su clave."""

    def __init__(self):
        self.keys = settings()
        self.api = httpx.Client(base_url="http://127.0.0.1:8070", timeout=60)
        self.erp = httpx.Client(
            base_url="http://127.0.0.1:8071/api/index.php",
            headers={"DOLAPIKEY": self.keys["ERP_API_KEY"]},
            timeout=60,
        )
        self.rng = random.Random()

    # --- Facturas nuevas

    def invoice(self, layout: str = PRACTICE_LAYOUTS[0], **changes) -> Drawn:
        """Una que nunca llegó: el número sale al azar."""
        truth = invent(layout, self.rng.randrange(10**6, 9 * 10**7), self.rng)
        truth = truth._replace(**changes)
        return Drawn(truth, layout, draw(truth, layout))

    def send(self, *drawn: Drawn, mail_id: str | None = None) -> EmailMessage:
        files = [(f"{one.truth.number}.pdf", one.pdf) for one in drawn]
        mail = letter(files, subject=f"Invoice {self.rng.randrange(10**9)}", mail_id=mail_id)
        post(mail)
        return mail

    # --- Mirar

    def wait[T](self, look: Callable[[], T], what: str, seconds: float = 45) -> T:
        """Espera a que `look` encuentre algo. Lo que todavía está apagado cuenta como "no"."""
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            try:
                if found := look():
                    return found
            except (httpx.HTTPError, OSError):
                pass
            time.sleep(0.5)
        raise AssertionError(f"no pasó en {seconds:.0f} s: {what}")

    def notices(self, *words: str) -> list[EmailMessage]:
        """Los avisos que nombran todo eso, en el asunto o adentro."""
        found = received(self.keys)
        return [m for m in found if all(w in f"{m['Subject']}\n{m.get_content()}" for w in words)]

    def notice(self, *words: str, seconds: float = 45) -> str:
        found = self.wait(lambda: self.notices(*words), f"el aviso de {words}", seconds)
        return f"{found[-1]['Subject']}\n{found[-1].get_content()}"

    def cases(self, one: Drawn) -> list[dict]:
        """Los casos de esa factura, el más viejo primero."""
        rows = self.api.get("/api/invoices").raise_for_status().json()
        return [row for row in reversed(rows) if row["number"] == one.truth.number]

    def case(self, one: Drawn, state: str = "waiting", seconds: float = 45) -> dict:
        def look():
            return next((c for c in self.cases(one) if c["state"] == state), None)

        return self.wait(look, f"{one.truth.number} en {state}", seconds)

    def sign(self, case_id: int, **body) -> httpx.Response:
        version = self.api.get(f"/api/invoices/{case_id}").json()["version"]
        body = {"by": "Ana", "version": version} | body
        return self.api.post(f"/api/invoices/{case_id}/approve", json=body)

    def in_erp(self, one: Drawn) -> list[dict]:
        """Las facturas con ese número que hay en Dolibarr, de cualquier proveedor."""
        query = {"sqlfilters": f"(t.ref_supplier:=:'{one.truth.number}')"}
        return self.erp.get("/supplierinvoices", params=query).raise_for_status().json()

    def loaded(self, one: Drawn, seconds: float = 45) -> dict:
        """Espera a que quede cargada, y comprueba que haya una sola, en borrador y con su total."""
        self.case(one, "loaded", seconds)
        found = self.in_erp(one)
        expect(len(found) == 1, f"en Dolibarr hay {len(found)} con el número {one.truth.number}")
        draft = found[0]
        field = "total_ttc" if one.truth.currency == "ARS" else "multicurrency_total_ttc"
        expect(Decimal(draft[field]) == one.truth.total, f"el total quedó en {draft[field]}")
        expect(draft["multicurrency_code"] == one.truth.currency, "quedó en otra moneda")
        expect(str(draft["status"]) == "0", "no quedó como borrador")
        return draft

    def flows_ready(self) -> bool:
        """n8n ya cargó los flujos: su puerta existe, y rechaza a quien no trae la clave."""
        return httpx.post(REMINDER, headers={"X-Api-Key": "wrong"}, timeout=20).status_code == 403

    # --- Romper

    def docker(self, *args: str) -> None:
        subprocess.run(["docker", "compose", *args], cwd=HERE, check=True, capture_output=True)

    def remind(self) -> None:
        headers = {"X-Api-Key": self.keys["HOOK_KEY"]}
        httpx.post(REMINDER, headers=headers, timeout=20).raise_for_status()

    def retry(self, flow: str, last: int = 1) -> None:
        """Lo que hace una persona en n8n: abrir las últimas que fallaron y apretar Retry."""
        with httpx.Client(base_url="http://127.0.0.1:5678/rest", timeout=30) as n8n:
            login = {
                "emailOrLdapLoginId": "office@desk.test",
                "password": self.keys["N8N_PASSWORD"],
            }
            n8n.post("/login", json=login).raise_for_status()
            asked = {
                "filter": f'{{"status":["error","crashed"],"workflowId":"{flow}"}}',
                "limit": last,
            }
            runs = n8n.get("/executions", params=asked).raise_for_status().json()["data"]["results"]
            for run in runs[:last]:
                path = f"/executions/{run['id']}/retry"
                n8n.post(path, json={"loadWorkflow": False}).raise_for_status()


# --- Lo de todos los días ---------------------------------------------------------------------


@part
def good(c: Circuit) -> None:
    """Una factura buena de cada proveedor: mail, aviso, firma y borrador con el mismo total."""
    drawn = [c.invoice(layout) for layout in PRACTICE_LAYOUTS]
    for one in drawn:
        c.send(one)
    for one in drawn:
        expect("Invoice to sign" in c.notice(one.truth.number), "no pide la firma")
        expect(not c.in_erp(one), "se cargó sin que nadie firme")
        c.sign(c.case(one)["id"]).raise_for_status()
    for one in drawn:
        c.loaded(one)


@part
def several_in_one_mail(c: Circuit) -> None:
    """Tres PDF en un mail son tres casos. La suma que no da se frena, y firmada igual se carga."""
    first, last = c.invoice(), c.invoice("dollars")
    wrong = c.invoice()
    wrong = c.invoice(total=wrong.truth.total)  # el total de otra: la suma no puede dar
    c.send(first, wrong, last)
    expect("net plus tax is" in c.notice(wrong.truth.number), "el aviso no dice por qué frenó")
    case_id = c.case(wrong)["id"]
    refused = c.sign(case_id)
    expect(refused.json() == {"detail": "unconfirmed", "rules": ["adds_up"]}, "la dejó firmar")
    c.sign(case_id, confirmed=["adds_up"]).raise_for_status()
    c.loaded(wrong)
    for one in (first, last):
        c.notice(one.truth.number)


@part
def no_pdf(c: Circuit) -> None:
    """Un mail sin factura también se avisa: nadie lo iba a mirar."""
    subject = c.send()["Subject"]
    expect("no invoice" in c.notice(subject), "el aviso no lo explica")


@part
def repeated(c: Circuit) -> None:
    """El mismo mail dos veces es un caso. La misma factura en otro mail es otro, y no se puede firmar."""
    one, mail_id = c.invoice(), make_msgid(domain="supplier.test")
    c.send(one, mail_id=mail_id)
    c.notice(one.truth.number)
    c.send(one, mail_id=mail_id)
    c.send(one)
    c.notice(one.truth.number, "it arrived before")
    cases = c.cases(one)
    expect(len(cases) == 2, f"quedaron {len(cases)} casos")
    expect(len(c.notices(one.truth.number)) == 2, "avisó de más")
    expect(c.sign(cases[1]["id"]).json()["detail"] == "repeated", "dejó firmar la repetida")
    c.sign(cases[0]["id"]).raise_for_status()
    c.loaded(one)


@part
def only_drafts(c: Circuit) -> None:
    """Con la clave de n8n no se puede confirmar, pagar, cambiar ni borrar nada en Dolibarr."""
    invoice = c.erp.get("/supplierinvoices", params={"limit": 1}).raise_for_status().json()[0]["id"]
    path = f"/supplierinvoices/{invoice}"
    for method, where, headers in (
        ("POST", f"{path}/validate", {}),
        ("POST", f"{path}/payments", {}),
        ("POST", f"{path}/validate.json", {}),
        ("PUT", path, {}),
        ("DELETE", path, {}),
        ("GET", path, {"X-HTTP-Method-Override": "DELETE"}),
        ("GET", f"{path}?http_method=PUT", {}),
        ("GET", f"{path}?http%5Fmethod=DELETE", {}),
        ("POST", "/thirdparties", {"X-HTTP-Method-Override": "DELETE"}),
        ("GET", "/users", {}),
        ("GET", "/bankaccounts", {}),
        ("GET", "/explorer", {}),
    ):
        answer = c.erp.request(method, where, headers=headers, json={} if method != "GET" else None)
        expect(answer.status_code == 403, f"{method} {where} dio {answer.status_code}")


# --- Lo que se cae ----------------------------------------------------------------------------


@part
def outage_api(c: Circuit) -> None:
    """Python apagado, y dos facturas en un mail: cada una falla y avisa por su cuenta, y al relanzarlas
    entran una sola vez."""
    title = "Something failed: 1. Invoice arrived"
    drawn, before = (c.invoice(), c.invoice()), len(c.notices(title))
    c.docker("stop", "api")
    try:
        c.send(*drawn)
        c.wait(lambda: len(c.notices(title)) == before + 2, "un aviso por cada una", 150)
        text = c.notice(title)
        expect("Retry" in text and "/executions/" in text, "el aviso no dice cómo seguir")
    finally:
        c.docker("start", "--wait", "api")
    c.retry("inboxFlow0000001", last=2)
    for one in drawn:
        c.notice(one.truth.number)
        expect(len(c.cases(one)) == 1, "quedó más de un caso")


@part
def outage_halfway(c: Circuit) -> None:
    """n8n se muere con una factura en la mano: al volver avisa, y relanzarla la hace entrar."""
    title = "Something failed: 1. Invoice arrived"
    one, before = c.invoice(), len(c.notices(title))
    c.docker("stop", "api")
    try:
        c.send(one)
        time.sleep(6)  # ya la tomó del correo, y está reintentando
        c.docker("kill", "n8n")
    finally:
        c.docker("start", "--wait", "api", "n8n")
    c.wait(lambda: len(c.notices(title)) > before, "el aviso de lo que quedó por la mitad", 60)
    c.retry("inboxFlow0000001")
    c.notice(one.truth.number)
    expect(len(c.cases(one)) == 1, "quedó más de un caso")


@part
def outage_erp(c: Circuit) -> None:
    """Dolibarr apagado: queda aprobada, y el recordatorio la carga una sola vez aunque insista."""
    one, before = c.invoice(), len(c.notices("Something failed: 2. Invoice approved"))
    c.send(one)
    case_id = c.case(one)["id"]
    c.docker("stop", "erp")
    try:
        c.sign(case_id).raise_for_status()
        c.wait(
            lambda: len(c.notices("Something failed: 2. Invoice approved")) > before,
            "el aviso de que no se pudo cargar",
            90,
        )
        expect(c.cases(one)[0]["state"] == "approved", "se perdió la firma")
    finally:
        c.docker("start", "--wait", "erp")
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(lambda _: c.remind(), range(4)))
    c.loaded(one, 90)
    time.sleep(5)  # que terminen los otros tres
    c.loaded(one)


@part
def outage_n8n(c: Circuit) -> None:
    """n8n apagado: lo que llegó y lo que se firmó mientras tanto no se pierde."""
    signed, late = c.invoice(), c.invoice()
    c.send(signed)
    case_id = c.case(signed)["id"]
    c.docker("stop", "n8n")
    try:
        c.sign(case_id).raise_for_status()
        c.send(late)
        c.wait(
            lambda: "n8n_did_not_answer" in c.api.get(f"/api/invoices/{case_id}").text,
            "que quede anotado que n8n no contestó",
            60,
        )
    finally:
        c.docker("start", "--wait", "n8n")
    c.notice(late.truth.number, seconds=60)
    c.wait(lambda: c.remind() is None, "que n8n atienda", 60)
    c.loaded(signed, 60)


def one_more(c: Circuit) -> None:
    """Una factura cualquiera, del mail al borrador: que todo haya vuelto a andar."""
    one = c.invoice()
    c.wait(lambda: c.send(one), "que el correo acepte mails", 60)
    c.notice(one.truth.number, seconds=90)
    c.sign(c.case(one)["id"]).raise_for_status()
    c.loaded(one, 60)


@part
def lost_mail(c: Circuit) -> None:
    """Un mail que n8n marcó como leído y olvidó: pasa si su base no contesta justo cuando llega. El
    control de cada día lo encuentra en la casilla."""
    one, title = c.invoice(), "never taken in until now: 1"
    before = len(c.notices(title))
    c.docker("stop", "n8n")
    try:
        c.send(one)
        with imaplib.IMAP4(*IMAP, timeout=20) as box:
            box.login(INVOICES, c.keys["MAIL_PASSWORD"])
            box.select("INBOX")
            box.store("1:*", "+FLAGS", "\\Seen")
    finally:
        c.docker("start", "--wait", "n8n")
    c.wait(c.flows_ready, "que n8n atienda", 60)
    time.sleep(5)
    expect(not c.cases(one), "n8n la tomó igual: esta prueba no probó nada")
    c.remind()
    c.wait(lambda: len(c.notices(title)) > before, "el aviso de que apareció", 60)
    c.sign(c.case(one)["id"]).raise_for_status()
    c.loaded(one)


@part
def restart_db(c: Circuit) -> None:
    """Se reinicia la base: la API y n8n se vuelven a conectar solos."""
    c.docker("stop", "db")
    c.docker("start", "--wait", "db")
    one_more(c)


@part
def restart_mail(c: Circuit) -> None:
    """Se reinicia el correo, que se olvida de todo: los mails nuevos entran igual."""
    c.docker("restart", "mail")
    c.docker("up", "-d", "--wait", "--no-recreate", "--no-deps", "mail", "n8n")
    one_more(c)


def main() -> None:
    parser = argparse.ArgumentParser(description="Prueba el circuito prendido.")
    parser.add_argument("--only", nargs="+", choices=PARTS, default=list(PARTS))
    chosen = parser.parse_args().only
    circuit = Circuit()
    try:
        reader = circuit.api.get("/healthz").raise_for_status().json()["reader"]
    except httpx.TransportError as error:
        raise SystemExit("La API no contesta. ¿Está prendido el circuito?") from error
    if reader == "recorded":
        raise SystemExit("Prendelo con READER=rules: el lector grabado no conoce facturas nuevas.")
    circuit.wait(circuit.flows_ready, "que n8n cargue los flujos", 120)
    failed = 0
    for name in chosen:
        start = time.monotonic()
        try:
            PARTS[name](circuit)
            result = "bien"
        except (AssertionError, httpx.HTTPError, subprocess.CalledProcessError) as error:
            failed += 1
            result = f"MAL: {error}"
        print(f"{name:<22} {time.monotonic() - start:5.0f} s  {result}", flush=True)
    raise SystemExit(f"Fallaron {failed} de {len(chosen)}." if failed else 0)


if __name__ == "__main__":
    main()
