"""El veredicto completo: del PDF que llegó a "pasa sola" o "la mira una persona"."""

import hashlib
import io

import pytest
from reportlab.pdfgen.canvas import Canvas
from test_p07_checks import GOOD, NOTHING, SUPPLIER, TEXT, TODAY, USUAL

from invoices.checks import Seen
from invoices.review import review


def draw(text: str) -> bytes:
    buffer = io.BytesIO()
    canvas = Canvas(buffer, invariant=1)
    lines = canvas.beginText(72, 750)
    lines.textLines(text)
    canvas.drawText(lines)
    canvas.save()
    return buffer.getvalue()


PDF = draw(TEXT)


def verdict(data=PDF, reader=lambda text: GOOD, seen=NOTHING):
    return review(data, reader, [SUPPLIER], seen, TODAY, USUAL)


def test_good_invoice_passes_alone():
    result = verdict()
    assert result.alone and result.stopped_by == () and result.reading == GOOD


def test_the_reader_gets_the_text_of_the_pdf():
    texts = []
    verdict(reader=lambda text: texts.append(text) or GOOD)
    assert "0003-00001207" in texts[0]


def test_a_check_that_fails_sends_it_to_a_person():
    result = verdict(reader=lambda text: GOOD._replace(total="121.000,01"))
    assert not result.alone and result.stopped_by == ("in_the_text",)


def test_the_same_file_twice_goes_to_a_person():
    seen = Seen(files={hashlib.sha256(PDF).hexdigest(): "caso-1"})
    assert verdict(seen=seen).stopped_by == ("not_seen",)


def test_unreadable_pdf_goes_to_a_person():
    result = verdict(data=b"esto no es un PDF")
    assert not result.alone and result.stopped_by == ("unreadable",) and result.reading is None


def test_a_reader_that_breaks_sends_it_to_a_person():
    def broken(text):
        raise RuntimeError("sin memoria en la placa")

    result = verdict(reader=broken)
    assert not result.alone and result.stopped_by == ("reader",) and result.reading is None


@pytest.mark.parametrize("wrong", [{"total": 121000}, {"taxes": None}, {"taxes": "21.000,00"}])
def test_a_reading_that_is_not_text_goes_to_a_person(wrong):
    """Un modelo puede devolver un número, o nada donde iban los impuestos: no se tiene que caer."""
    result = verdict(reader=lambda text: GOOD._replace(**wrong))
    assert not result.alone and result.stopped_by == ("reader",) and result.reading is None
