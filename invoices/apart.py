"""Leer el PDF en otro proceso, con reloj.

Un PDF preparado para molestar puede dejar girando al programa que lo abre. Acá se lo abre aparte: si
tarda de más se corta ese proceso y nada más, y la factura va a una persona. Ese proceso tampoco recibe
las claves del circuito.

    python -m invoices.apart < factura.pdf    # lo que hace el otro proceso
"""

import io
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import NamedTuple

from pypdf import PageObject, PdfReader

from .pdf import PdfConfig, PdfProblem, read_pdf

PROJECT = Path(__file__).resolve().parents[1]
MAX_LETTERS = 60_000  # la más larga de la práctica tiene 18.000
MAX_MEMORY = 1_500_000_000  # solo se puede poner en Linux, que es donde corre en Docker
NEEDED = ("PATH", "SYSTEMROOT", "LD_LIBRARY_PATH")  # sin esto, Python no arranca


class Pages(NamedTuple):
    """El texto del PDF y qué hojas son solo una foto (la primera es la 1)."""

    text: str
    photos: tuple[int, ...] = ()


def bare_environment() -> dict[str, str]:
    return {name: os.environ[name] for name in NEEDED if name in os.environ}


def read_apart(data: bytes, seconds: float = 30) -> Pages:
    """Lo mismo que `read_pdf`, sin riesgo de quedarse colgado."""
    if len(data) > PdfConfig.max_bytes:
        raise PdfProblem("too_big")
    try:
        done = subprocess.run(
            [sys.executable, "-X", "utf8", "-m", "invoices.apart"],
            input=data,
            check=False,
            capture_output=True,
            timeout=seconds,
            cwd=PROJECT,
            env=bare_environment(),
        )
        answer = json.loads(done.stdout)
    except subprocess.TimeoutExpired as error:
        raise PdfProblem("too_slow") from error
    except ValueError as error:  # el otro proceso se murió sin contestar
        raise PdfProblem("broken") from error
    if "problem" in answer:
        raise PdfProblem(answer["problem"])
    if len(answer["text"]) > MAX_LETTERS:
        raise PdfProblem("too_long")
    return Pages(answer["text"], tuple(answer["photos"]))


def is_photo(page: PageObject) -> bool:
    """Si la hoja tiene algún dibujo o foto y casi nada escrito."""
    letters = sum(letter.isalnum() for letter in page.extract_text())
    resources = page.get("/Resources", {}).get_object()
    return letters < PdfConfig.min_letters and bool(resources.get("/XObject"))


def look(data: bytes) -> dict:
    """Lo que contesta el otro proceso."""
    try:
        text = read_pdf(data)
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            reader.decrypt("")
        photos = [place for place, page in enumerate(reader.pages, start=1) if is_photo(page)]
    except PdfProblem as problem:
        return {"problem": problem.reason}
    except Exception:  # noqa: BLE001 — un PDF roto puede fallar de mil maneras
        return {"problem": "broken"}
    return {"text": storable(text), "photos": photos}


def storable(text: str) -> str:
    """Sin las letras rotas que un PDF puede traer y ninguna base acepta."""
    return text.replace("\0", " ").encode("utf-8", "replace").decode()


def main() -> None:
    if sys.platform != "win32":
        import resource

        resource.setrlimit(resource.RLIMIT_AS, (MAX_MEMORY, MAX_MEMORY))
    print(json.dumps(look(sys.stdin.buffer.read())))


if __name__ == "__main__":
    main()
