"""Las facturas públicas de IDSEM: leer algunas sin bajar el zip de 31 GB, y entender sus respuestas.

IDSEM son facturas de luz españolas inventadas por un programa, con diseños de empresas reales.
Sánchez, Salgado, García y Monzón (Universidad de Las Palmas de Gran Canaria), licencia CC BY 4.0:
https://doi.org/10.5281/zenodo.6373179

Un zip lleva al final un índice que dice dónde empieza cada archivo adentro. Leyendo ese índice se
puede pedir solo el pedazo que interesa, como quien va directo a una página de un libro.
"""

import random
import re
import struct
import zlib
from collections.abc import Callable, Iterable
from datetime import date
from decimal import Decimal
from typing import NamedTuple

from .values import ValueProblem, amount, date_of

URL = "https://zenodo.org/api/records/6373179/files/idsem.zip/content"
SIZE = 30_912_082_244

PRACTICE = (1, 2, 4)  # los diseños que se miran para ajustar los lectores
EXAM = (3, 5, 6)  # los que nadie mira: el 3 y el 6 son casi gemelos y van del mismo lado
SEEN = "Invoice0001"  # se vio al diseñar el proyecto: queda afuera de los sorteos
# En el papel no está el nombre del proveedor tal como lo dan sus respuestas: nadie podría sacarlo.
UNANSWERABLE = frozenset({"idsem/training/template5/Invoice0316"})
FILES = (".pdf", ".json", "_ann.pdf")  # la factura, sus respuestas y la copia anotada

# Cómo se llama en IDSEM cada dato que nos importa.
CODES = {
    "supplier": "C1",
    "tax_id": "C2",
    "number": "F1",
    "issued": "F3",
    "due": "G3",
    "net": "J4",
    "taxes": ("N8", "N5"),
    "total": "J5",
}
REQUIRED = frozenset({"C1", "C2", "F1", "F3", "J4", "N8", "N5", "J5"})

WRAP = 2**32  # el índice guarda cada lugar en 32 bits: pasados los 4 GB, vuelve a empezar de cero
TAIL = 65_557  # lo más lejos del final que puede estar el cierre de un zip
MARGIN = 256  # lugar de sobra para el encabezado que va antes de cada archivo

type Fetch = Callable[[int, int], bytes]  # trae los bytes entre dos lugares, los dos incluidos


class DataError(Exception):
    """Lo que llegó no es lo que se esperaba."""


class Entry(NamedTuple):
    """Un renglón del índice: dónde está un archivo adentro del zip y cómo comprobar que llegó bien."""

    name: str
    offset: int
    packed: int
    size: int
    crc: int
    method: int


class Truth(NamedTuple):
    """Las respuestas de una factura: lo que un lector perfecto tendría que sacar."""

    supplier: str
    tax_id: str
    number: str
    issued: date
    due: date | None
    net: Decimal
    taxes: tuple[Decimal, ...]
    total: Decimal
    currency: str
    account: str | None


def read_index(fetch: Fetch, size: int) -> list[Entry]:
    """El índice del zip, con los lugares de verdad.

    El zip está mal cerrado: guarda cada lugar "módulo 4 GB", como un cuentakilómetros que da la
    vuelta. Los archivos están en orden, así que cada vez que un lugar es menor que el anterior, dio
    una vuelta más. Y como tampoco se puede creer dónde dice que empieza el índice, se calcula desde
    el cierre para atrás.
    """
    first = max(0, size - TAIL)
    tail = fetch(first, size - 1)
    end = tail.rfind(b"PK\5\6")
    if end < 0 or len(tail) != size - first or len(tail) - end < 22:
        raise DataError("no llegó el final del zip")
    length = struct.unpack("<L", tail[end + 12 : end + 16])[0]
    start = first + end - length
    index = fetch(start, start + length - 1) if start < first else tail[start - first : end]
    if len(index) != length:
        raise DataError("el índice del zip llegó cortado")

    entries, position, turns, previous = [], 0, 0, 0
    while position < length:
        if index[position : position + 4] != b"PK\1\2":
            raise DataError("el índice del zip está dañado")
        header = struct.unpack("<4s6H3L5H2L", index[position : position + 46])
        method, crc, packed, full, name_size, extra, comment = header[4], *header[7:13]
        if header[-1] < previous:
            turns += 1
        previous = header[-1]
        name = index[position + 46 : position + 46 + name_size].decode("utf-8")
        position += 46 + name_size + extra + comment
        if not name.startswith("__MACOSX/") and not name.endswith("/"):
            entries.append(Entry(name, turns * WRAP + previous, packed, full, crc, method))
    return entries


def read_file(fetch: Fetch, entry: Entry) -> bytes:
    """Un archivo del zip, descomprimido y comprobado contra la cuenta de control del índice."""
    name = entry.name.encode("utf-8")
    data = fetch(entry.offset, entry.offset + 30 + len(name) + MARGIN + entry.packed)
    if data[:4] != b"PK\3\4" or data[30 : 30 + len(name)] != name:
        raise DataError(f"en ese lugar no está {entry.name}")
    start = 30 + sum(struct.unpack("<2H", data[26:30]))
    packed = data[start : start + entry.packed]
    if entry.method == 8:
        try:
            content = zlib.decompress(packed, wbits=-15)
        except zlib.error as error:
            raise DataError(f"{entry.name} no se puede descomprimir") from error
    elif entry.method == 0:
        content = packed
    else:
        raise DataError(f"{entry.name} usa una compresión desconocida ({entry.method})")
    if len(content) != entry.size or zlib.crc32(content) != entry.crc:
        raise DataError(f"{entry.name} llegó dañado")
    return content


def truth_from(labels: dict) -> Truth:
    """Las respuestas de una factura, a partir de sus etiquetas. Falta una obligatoria: error."""

    def text(code: str) -> str:
        return str(labels.get(code, "")).strip()

    if missing := sorted(code for code in REQUIRED if not text(code)):
        raise DataError(f"faltan respuestas: {', '.join(missing)}")
    try:
        return Truth(
            supplier=text("C1"),
            tax_id=text("C2"),
            number=text("F1"),
            issued=date_of(text("F3")),
            due=date_of(text("G3")) if text("G3") else None,
            net=amount(text("J4")),
            taxes=tuple(amount(text(code)) for code in CODES["taxes"]),
            total=amount(text("J5")),
            currency="EUR",
            account=None,  # se cobran por débito: la cuenta impresa es la del cliente
        )
    except ValueProblem as error:
        raise DataError(f"una respuesta no se entiende: {error}") from error


def printed_codes(text: str) -> set[str]:
    """Qué datos trae impresos una factura, según su copia anotada ("#J5 191,32 #J5").

    Una letra chica atrás es otra forma de escribir el mismo dato: "F3s" es "F3".
    """
    return set(re.findall(r"#([A-Z][0-9A-Z])[a-z]?\b", text))


def pick(entries: Iterable[Entry], layout: int, count: int, seed: int = 7) -> list[str]:
    """Sortea facturas de un diseño, siempre las mismas. Devuelve los nombres sin terminación."""
    names = {entry.name for entry in entries}
    folder = f"idsem/training/template{layout}/"  # solo las de "training" traen respuestas
    stems = sorted(
        name.removesuffix(".json")
        for name in names
        if name.startswith(folder) and name.endswith(".json") and SEEN not in name
    )
    whole = [stem for stem in stems if all(stem + end in names for end in FILES)]
    if len(whole) < count:
        raise DataError(f"el diseño {layout} tiene {len(whole)} facturas completas, no {count}")
    rng = random.Random(f"{seed}-{layout}")
    chosen = rng.sample(whole, count)
    for stem in UNANSWERABLE.intersection(chosen):  # sale una y se sortea otra: el resto no cambia
        spare = [one for one in whole if one not in chosen and one not in UNANSWERABLE]
        chosen[chosen.index(stem)] = rng.choice(spare)
    return sorted(chosen)
