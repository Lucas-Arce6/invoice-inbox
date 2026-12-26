"""Sacar el texto de un PDF que mandó un desconocido, sin que nada raro corte el programa."""

import io

import pytest
from PIL import Image
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen.canvas import Canvas

from invoices.pdf import PdfConfig, PdfProblem, read_pdf

LINE = "Factura 0003-00001207 de Papelera del Sur, total $ 121.000,00"


def draw(pages: list[str], picture: bool = False, **options) -> bytes:
    """Un PDF con un renglón por página o, si `picture`, con una foto en vez de letras."""
    buffer = io.BytesIO()
    canvas = Canvas(buffer, invariant=1, **options)
    for text in pages:
        if picture:
            canvas.drawImage(ImageReader(Image.new("RGB", (200, 80), "white")), 72, 700)
        else:
            canvas.drawString(72, 700, text)
        canvas.showPage()
    canvas.save()
    return buffer.getvalue()


def test_text_of_every_page_in_order():
    text = read_pdf(draw([f"{LINE} (hoja {n})" for n in (1, 2, 3)]))
    assert "121.000,00" in text
    assert text.index("hoja 1") < text.index("hoja 2") < text.index("hoja 3")


GOOD = draw([LINE])


@pytest.mark.parametrize(
    ("data", "reason"),
    [
        (GOOD + b" " * 10_000_000, "too_big"),
        (draw([LINE] * 21), "too_long"),
        (draw([LINE], encrypt="secreto"), "locked"),
        (GOOD[: len(GOOD) // 2], "broken"),
        (b"Hola, te paso la factura", "broken"),
        (b"", "broken"),
        (draw([""], picture=True), "no_text"),
        (draw(["Pag. 1"]), "no_text"),  # dos letras sueltas no son una factura
    ],
    ids=["grande", "largo", "clave", "cortado", "no es pdf", "vacío", "foto", "casi nada"],
)
def test_bad_files_give_a_reason(data, reason):
    with pytest.raises(PdfProblem) as problem:
        read_pdf(data)
    assert problem.value.reason == reason


def test_a_value_stays_next_to_its_label():
    """Aunque el PDF guarde primero todos los rótulos y después los importes, se lee por renglón."""
    buffer = io.BytesIO()
    canvas = Canvas(buffer, invariant=1)
    for x, column in (
        (72, ["Neto gravado", "IVA 21%", "Total"]),
        (300, ["100,00", "21,00", "121,00"]),
    ):
        for row, text in enumerate(column):
            canvas.drawString(x, 700 - 20 * row, text)
    canvas.save()
    lines = [
        line.split() for line in read_pdf(buffer.getvalue(), PdfConfig(min_letters=9)).splitlines()
    ]
    assert lines == [["Neto", "gravado", "100,00"], ["IVA", "21%", "21,00"], ["Total", "121,00"]]


@pytest.mark.parametrize("way", ["se gira la hoja", "se giran las letras"])
def test_sideways_text_is_kept_apart(way):
    """El texto girado del margen no se mezcla con los renglones, pero tampoco se pierde."""
    buffer = io.BytesIO()
    canvas = Canvas(buffer, invariant=1)
    canvas.drawString(72, 700, LINE)
    aside = "Inscripta en el registro con CUIT 30-00000001-5"
    if way == "se gira la hoja":
        canvas.rotate(90)
        canvas.drawString(600, -40, aside)
    else:
        letters = canvas.beginText()
        letters.setTextTransform(0, 1, -1, 0, 40, 600)
        letters.textOut(aside)
        canvas.drawText(letters)
    canvas.save()
    lines = [" ".join(line.split()) for line in read_pdf(buffer.getvalue()).splitlines()]
    assert lines == [LINE, aside]


def test_the_limits_are_included():
    """Justo en el tope, pasa: 20 páginas y exactamente los bytes permitidos."""
    twenty = draw([LINE] * 20)
    assert read_pdf(twenty, PdfConfig(max_bytes=len(twenty))).count("Papelera") == 20


def test_owner_only_password_can_be_read():
    """Muchas facturas prohíben editar pero se abren sin clave: esas se leen."""
    from reportlab.lib.pdfencrypt import StandardEncryption

    data = draw([LINE], encrypt=StandardEncryption("", "dueño", canModify=0))
    assert "121.000,00" in read_pdf(data)
