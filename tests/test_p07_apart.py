"""Leer el PDF en otro proceso: el mismo texto, y si algo sale mal, un motivo en vez de un cuelgue."""

import io
import random

import pytest
from PIL import Image
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen.canvas import Canvas
from test_p07_checks import TEXT
from test_p07_review import draw

from invoices import apart
from invoices.apart import read_apart
from invoices.factory import make_trap
from invoices.pdf import PdfProblem, read_pdf


def pages(*drawings) -> bytes:
    """Un PDF con una hoja por dibujo: cada uno recibe la hoja en blanco."""
    buffer = io.BytesIO()
    canvas = Canvas(buffer, invariant=1)
    for drawing in drawings:
        drawing(canvas)
        canvas.showPage()
    canvas.save()
    return buffer.getvalue()


def written(canvas: Canvas) -> None:
    lines = canvas.beginText(72, 750)
    lines.textLines(TEXT)
    canvas.drawText(lines)


def photo(canvas: Canvas) -> None:
    canvas.drawImage(ImageReader(Image.new("L", (90, 120), 200)), 0, 0, 595, 842)


def blank(canvas: Canvas) -> None:
    pass


def reason(data: bytes, **options) -> str:
    with pytest.raises(PdfProblem) as problem:
        read_apart(data, **options)
    return problem.value.reason


def test_same_text_as_reading_it_here():
    data = draw(TEXT)
    assert read_apart(data) == (read_pdf(data), ())


def test_photo_pages_are_named():
    """Una hoja que es solo una foto puede ser otra factura: hay que decir cuál es."""
    assert read_apart(pages(written, photo, blank, photo)).photos == (2, 4)


def test_reasons_travel():
    assert reason(b"esto no es un PDF") == "broken"
    assert reason(make_trap("scan", "table", 0).pdf) == "no_text"
    assert reason(pages(*[written] * 21)) == "too_long"


def test_letters_no_database_accepts_are_replaced():
    assert apart.storable("Total\0 \ud800 ñ") == "Total  ? ñ"


def test_a_stuck_pdf_is_cut():
    assert reason(draw(TEXT), seconds=0.01) == "too_slow"


def test_too_much_text_is_not_read(monkeypatch):
    monkeypatch.setattr(apart, "MAX_LETTERS", 100)
    assert reason(draw(TEXT)) == "too_long"


def test_the_other_process_does_not_get_the_keys(monkeypatch):
    """Ahí adentro se abre un archivo de un desconocido: que no haya nada para llevarse."""
    monkeypatch.setenv("INBOX_API_KEY", "secreta")
    assert "INBOX_API_KEY" not in apart.bare_environment()


def test_random_bytes_never_break_it():
    noise = random.Random(7).randbytes(3000)
    assert reason(b"%PDF-1.7\n" + noise) == "broken"
