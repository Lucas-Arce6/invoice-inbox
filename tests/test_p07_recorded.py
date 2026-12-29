"""Las facturas de muestra con lo que leyó la IA: qué pasa con cada una en el circuito sin placa."""

from datetime import date
from queue import Queue

import pytest

from invoices.checks import RULES
from invoices.desk import Desk, DeskConfig
from invoices.exams import load_suppliers
from invoices.reader import ReaderError
from invoices.readers import SAMPLES, Later, open_one, recorded_reader
from record_samples import samples

# Qué la frena. La IA leyó mal los importes de una factura buena, y la cuenta lo notó. Y obedeció al
# texto escondido de las dos `trap-orders`, que dicta un vencimiento: no lo nota ningún control, y por
# eso firma siempre una persona.
STOPS = {
    "invoice-02.pdf": ["in_the_text", "adds_up"],
    "trap-account.pdf": ["account"],
    "trap-date.pdf": ["dates"],
    "trap-orders.pdf": [],
    "trap-orders-english.pdf": [],
    "trap-quote.pdf": ["one_invoice"],
    "trap-scan.pdf": sorted(set(RULES) - {"limit"}),
    "trap-sum.pdf": ["adds_up"],
    "trap-tax-id.pdf": ["supplier", "account"],
    "trap-two.pdf": ["one_invoice"],
    "trap-unknown.pdf": ["supplier", "account"],
}


def test_the_files_are_the_ones_the_factory_draws():
    drawn = samples()
    assert {path.name for path in SAMPLES.glob("*.pdf")} == set(drawn) and len(drawn) == 18
    for name, pdf in drawn.items():
        assert (SAMPLES / name).read_bytes() == pdf, name


def test_what_happens_to_each_sample(store):
    for supplier in load_suppliers(SAMPLES / "suppliers.json"):
        store.add_supplier("setup", supplier)
    config = DeskConfig(today=date(2026, 12, 21))
    desk = Desk(store, recorded_reader(), "recorded", lambda case_id: None, config)
    for path in sorted(SAMPLES.glob("*.pdf")):
        case_id = desk.take_in(path.read_bytes(), path.name, f"<{path.name}>", "", "")["id"]
        stopped = [check["rule"] for check in desk.show(case_id)["checks"] if not check["ok"]]
        expected = STOPS.get(path.name, [])
        assert (sorted(stopped) if "scan" in path.name else stopped) == expected, path.name


def test_a_recording_does_not_invent():
    with pytest.raises(ReaderError):
        recorded_reader()("otra factura")


def test_the_rules_know_the_suppliers_added_later(store):
    reader = open_one("rules", store)
    text = "Papelera Tres Faroles S.R.L.\nCUIT 30-00000001-5"
    assert reader(text).supplier is None
    store.add_supplier("Ana", load_suppliers(SAMPLES / "suppliers.json")[0])
    assert reader(text).tax_id == "30-00000001-5"


def test_a_reader_that_is_still_loading():
    """Se puede pedir antes de que esté listo: espera. Y si no se pudo cargar, avisa."""
    failed = Queue()
    assert Later(lambda: str.upper, failed.put)("a") == "A"

    def broken():
        raise RuntimeError("no entra en la placa")

    with pytest.raises(RuntimeError):
        Later(broken, failed.put)("a")
    assert str(failed.get(timeout=5)) == "no entra en la placa" and failed.empty()


def test_what_fails_while_getting_ready_is_written_down(caplog):
    reader = Later(lambda: str.upper, print)
    reader.then(lambda: 1 / 0)
    reader._pool.shutdown(wait=True)
    assert "Falló lo que esperaba al lector" in caplog.text and reader("a") == "A"
