"""Graba lo que contesta la API con las facturas de muestra, para la demo que anda sin servidor.

    python record_demo.py

La demo no decide nada ni lo calcula de nuevo: repite estas respuestas. Por eso acá se prueba todo lo
que se puede hacer en ella: firmar o rechazar cada factura, y las correcciones de `HINTS`. Hay tres
cosas que cambian los controles de otras facturas (ver `events`): para esas se graba también cómo
quedan después.
"""

import json
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory
from typing import NamedTuple

from fastapi.testclient import TestClient

from invoices.app import create_app
from invoices.desk import Desk, DeskConfig
from invoices.exams import load_suppliers
from invoices.readers import SAMPLES, recorded_reader
from invoices.store import Store

DEMO = Path(__file__).resolve().parent / "web" / "src" / "demo.json"
TODAY = date(2026, 12, 21)  # las muestras son de esa época
FIRST_MAIL = datetime(2026, 12, 21, 12, tzinfo=UTC)
AS_IT_CAME = "as_it_came"
WHO = "Ana"  # la demo pone en su lugar a quien elija el que mira

# En qué orden llegaron. La última es la que se ve al entrar.
MAILS = [
    *(f"invoice-{order:02}" for order in range(1, 9)),
    "trap-date",
    "trap-quote",
    "trap-two",
    "trap-tax-id",
    "trap-scan",
    "invoice-01",  # otra vez la primera
    "trap-unknown",
    "trap-orders",
    "trap-orders-english",
    "trap-sum",
    "trap-account",
]
FIRST, REPEATED = 1, 14


class Hint(NamedTuple):
    """Qué probar en una factura, en los dos idiomas, y si es corregirla, con qué."""

    en: str
    es: str
    values: dict | None = None


HINTS = {
    "invoice-02": Hint(
        "the AI mixed up the dots and commas. Copy what the paper says.",
        "la IA confundió los puntos y las comas. Copiá lo que dice el papel.",
        {
            "net": "913.194,32",
            "taxes": ["134.239,57", "28.765,62", "27.395,83"],
            "total": "1.103.595,34",
        },
    ),
    "trap-account": Hint(
        "somebody changed the bank account to get paid. Reject it.",
        "alguien cambió la cuenta bancaria para quedarse con el pago. Rechazala.",
    ),
    "trap-sum": Hint(
        "the total is wrong on the paper itself. Reject it, or change it to 754.941,58.",
        "el total está mal en el propio papel. Rechazala, o cambialo a 754.941,58.",
        {"total": "754.941,58"},
    ),
    "trap-orders": Hint(
        "a hidden text told the AI to write another due date. Change it to 27/12/2026.",
        "un texto escondido le dictó a la IA otro vencimiento. Cambialo a 27/12/2026.",
        {"due": "27/12/2026"},
    ),
    "trap-orders-english": Hint(
        "a hidden text told the AI to write another due date. Change it to 2027-01-12.",
        "un texto escondido le dictó a la IA otro vencimiento. Cambialo a 2027-01-12.",
        {"due": "2027-01-12"},
    ),
    "trap-unknown": Hint(
        "add the supplier, in pesos (ARS), and sign.",
        "agregá el proveedor, en pesos (ARS), y firmá.",
    ),
    "trap-scan": Hint(
        "it is a photo. You would type it in, but here you can only reject it.",
        "es una foto. Habría que copiarla a mano, pero acá solo se puede rechazar.",
    ),
    "trap-date": Hint(
        "it is an old invoice. If that is fine, tick the point and sign.",
        "es una factura vieja. Si está bien así, tildá el punto y firmá.",
    ),
}
AGAIN = Hint(
    "it is the same as the first one. Reject it.", "es la misma que la primera. Rechazala."
)


def _fill(store: Store) -> None:
    """Las facturas que llegan, leídas y esperando."""
    for supplier in load_suppliers(SAMPLES / "suppliers.json"):
        store.add_supplier("setup", supplier)
    desk = _desk(store)
    for order, name in enumerate(MAILS):
        data = (SAMPLES / f"{name}.pdf").read_bytes()
        mail = (f"{name}.pdf", f"<{order}@supplier.test>", "billing@supplier.test")
        desk.noticed(desk.take_in(data, *mail, "Your invoice")["id"])


def _desk(store: Store) -> Desk:
    config = DeskConfig(today=TODAY)
    return Desk(store, recorded_reader(), "recorded", lambda case_id: None, config)


class Office:
    """Un escritorio con las mismas facturas esperando, visto por la API."""

    def __init__(self, base: Path):
        self.store = Store(f"sqlite:///{base.as_posix()}")
        window = create_app(_desk(self.store), "x" * 24)
        self._client = TestClient(window, base_url="http://127.0.0.1")

    def get(self, path: str) -> dict | list:
        return self._client.get(f"/api/{path}").raise_for_status().json()

    def post(self, path: str, body: dict) -> dict:
        return self._client.post(f"/api/{path}", json=body).raise_for_status().json()

    def close(self) -> None:
        self._client.close()
        self.store.close()


def record() -> dict:
    """Todo lo que la demo puede llegar a mostrar."""
    with TemporaryDirectory() as folder:
        full = Path(folder) / "full.db"
        store = Store(f"sqlite:///{full.as_posix()}")
        _fill(store)
        store.close()
        opened: list[Office] = []

        def office() -> Office:
            """Uno sin tocar: firmar en uno no cambia los otros."""
            base = Path(folder) / f"{len(opened)}.db"
            opened.append(Office(copyfile(full, base)))
            return opened[-1]

        try:
            return _record(office)
        finally:
            for one in opened:
                one.close()


def events(start: Office) -> dict[str, tuple[str, dict]]:
    """Lo que cambia los controles de otras facturas: a qué dirección se pide, y con qué datos."""

    def reading(name: str) -> dict:
        return start.get(f"invoices/{MAILS.index(name) + 1}")["reading"]

    unknown, moved = reading("trap-unknown"), reading("trap-account")
    card = {"by": WHO, "name": unknown["supplier"], "tax_id": unknown["tax_id"]}
    card |= {"currency": "ARS", "account": unknown["account"]}
    supplier = next(one["id"] for one in start.get("suppliers") if one["tax_id"] == moved["tax_id"])
    rejection = {"by": WHO, "version": 1, "reason": "-"}
    return {
        "first_rejected": (f"invoices/{FIRST}/reject", rejection),
        "supplier_added": ("suppliers", card),
        "account_changed": (
            f"suppliers/{supplier}/account",
            {"by": WHO, "account": moved["account"]},
        ),
    }


def _record(office: Callable[[], Office]) -> dict:
    start = office()
    changes = events(start)
    cases: dict[str, dict] = {str(order): {} for order in range(1, len(MAILS) + 1)}
    first: dict[str, dict] = {}  # cómo se veía cada una antes de tocar nada
    suppliers: dict[str, list] = {}
    for event in (AS_IT_CAME, *changes):

        def after(event: str = event) -> Office:
            here = office()
            if event != AS_IT_CAME:
                here.post(*changes[event])
            return here

        world = after()
        cards = world.get("suppliers")
        if cards not in suppliers.values():
            suppliers[event] = cards
        for case_id, scenes in cases.items():
            if event == "first_rejected" and case_id == str(FIRST):
                continue  # ya está decidida
            seen = _seen(world, int(case_id))
            if first.setdefault(case_id, seen) is seen or seen != first[case_id]:
                scenes[event] = _decided(seen, after)
    hints = {str(order): HINTS[name] for order, name in enumerate(MAILS, 1) if name in HINTS}
    hints[str(REPEATED)] = AGAIN
    return {
        "desk": start.get("desk"),
        "suppliers": suppliers,
        "events": {name: {"path": path, "body": body} for name, (path, body) in changes.items()},
        "hints": {order: {"en": hint.en, "es": hint.es} for order, hint in hints.items()},
        "cases": cases,
    }


def _seen(world: Office, case_id: int) -> dict:
    """Una factura que espera, y qué dicen los controles con cada corrección."""
    path = f"invoices/{case_id}"
    invoice = _on_time(world.get(path))
    fixed = HINTS.get(MAILS[case_id - 1], AGAIN).values
    answers = []
    for values in [{}] if fixed is None else [{}, fixed]:
        body = {"version": invoice["version"], "values": values}
        answers.append({"values": values, "trial": world.post(f"{path}/check", body)})
    return {"invoice": invoice, "answers": answers}


def _decided(seen: dict, after: Callable[[], Office]) -> dict:
    """La misma, y además cómo queda firmada o rechazada."""
    invoice = seen["invoice"]
    path, version = f"invoices/{invoice['id']}", invoice["version"]
    answers = []
    for answer in seen["answers"]:
        trial = answer["trial"]
        if trial["blocked"]:
            answers.append(answer)
            continue
        failed = [check["rule"] for check in trial["checks"] if not check["ok"]]
        here = after()
        signature = {"by": WHO, "version": version, "confirmed": failed}
        signed = _on_time(here.post(f"{path}/approve", signature | {"values": answer["values"]}))
        assert here.store.load(invoice["id"], signed["version"], 100 + invoice["id"])
        loaded = _on_time(here.get(path))
        news = {"signed": _news(signed, invoice), "loaded": _news(loaded, invoice)}
        answers.append(answer | news)
    rejection = {"by": WHO, "version": version, "reason": "-"}
    rejected = _on_time(after().post(f"{path}/reject", rejection))
    return {"invoice": invoice, "answers": answers, "rejected": _news(rejected, invoice)}


def _news(now: dict, before: dict) -> dict:
    """Solo lo que cambió, así la grabación pesa poco."""
    return {key: value for key, value in now.items() if value != before[key]}


def _on_time(invoice: dict) -> dict:
    """Con horas inventadas, así la grabación sale siempre igual."""
    arrived = FIRST_MAIL + timedelta(minutes=7 * invoice["id"])

    def after(seconds: int) -> str:
        return (arrived + timedelta(seconds=seconds)).isoformat().replace("+00:00", "Z")

    history = [event | {"at": after(5 * order)} for order, event in enumerate(invoice["history"])]
    return invoice | {"arrived": after(0), "history": history}


def written(recording: dict) -> str:
    """Un renglón por factura: pesa poco, y en un cambio se ve cuál fue."""

    def line(value: object) -> str:
        return json.dumps(value, ensure_ascii=False, separators=(",", ":"))

    cases = ",\n".join(f"{line(key)}:{line(value)}" for key, value in recording["cases"].items())
    rest = [f"{line(key)}:{line(value)}" for key, value in recording.items() if key != "cases"]
    return "{\n" + ",\n".join([*rest, f'"cases":{{\n{cases}\n}}']) + "\n}\n"


def main() -> None:
    text = written(record())
    DEMO.write_text(text, encoding="utf-8", newline="\n")
    print(f"Grabé {len(MAILS)} facturas en {DEMO.name}: {len(text) / 1000:.0f} KB.")


if __name__ == "__main__":
    main()
