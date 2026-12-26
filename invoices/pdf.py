"""Sacar el texto de un PDF. Llega por mail de cualquiera: si algo no va, dice por qué y no lo lee."""

import io
import logging
from dataclasses import dataclass

from pypdf import PageObject, PdfReader

from .values import same_text

# Avisa por cada hoja con texto de costado: acá se lo lee aparte, así que no se pierde nada.
logging.getLogger("pypdf").setLevel(logging.ERROR)


@dataclass(frozen=True)
class PdfConfig:
    """Hasta dónde se acepta un PDF."""

    max_bytes: int = 10_000_000
    max_pages: int = 20
    min_letters: int = 40  # con menos que esto es una foto o un papel escaneado


class PdfProblem(Exception):
    """El PDF no se puede leer. `reason` dice por qué, con una palabra fija para la pantalla."""

    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason  # "too_big", "too_long", "locked", "broken" o "no_text"


def page_text(page: PageObject) -> str:
    """El texto de una hoja, renglón por renglón, y al final lo que esté escrito de costado."""
    straight = page.extract_text(extraction_mode="layout", layout_mode_space_vertically=False)
    sideways = page.extract_text(orientations=(90, 180, 270))
    known = same_text(straight)
    lost = [line for line in sideways.splitlines() if same_text(line) not in known]
    return "\n".join([straight, *lost])


def read_pdf(data: bytes, config: PdfConfig = PdfConfig()) -> str:
    """El texto de todas las páginas, en orden. No mira fotos: un papel escaneado no trae texto.

    Respeta el lugar de cada cosa en la hoja: así un importe queda en el renglón de su rótulo aunque
    el PDF los guarde por separado.
    """
    if len(data) > config.max_bytes:
        raise PdfProblem("too_big")
    try:
        reader = PdfReader(io.BytesIO(data))
        # Una clave vacía abre los que solo prohíben editar.
        locked = reader.is_encrypted and not reader.decrypt("")
        pages = 0 if locked else len(reader.pages)
        if not locked and 0 < pages <= config.max_pages:
            text = "\n".join(page_text(page) for page in reader.pages)
    except Exception as error:  # un PDF roto puede fallar de mil maneras: todas terminan igual
        raise PdfProblem("broken") from error
    if locked:
        raise PdfProblem("locked")
    if pages == 0:
        raise PdfProblem("broken")
    if pages > config.max_pages:
        raise PdfProblem("too_long")
    if sum(letter.isalnum() for letter in text) < config.min_letters:
        raise PdfProblem("no_text")
    return text
