"""El recorrido completo de una factura: del PDF que llegó al veredicto."""

import hashlib
from collections.abc import Callable, Sequence
from datetime import date
from typing import NamedTuple

from .checks import CheckConfig, Reading, Seen, Supplier, run_checks
from .pdf import PdfProblem, read_pdf

type Reader = Callable[[str], Reading]  # del texto del papel a los datos: las reglas o el modelo


class Verdict(NamedTuple):
    """Si pasa sola o la mira una persona, y qué la frenó."""

    alone: bool
    stopped_by: tuple[str, ...]  # controles de `RULES`, o "unreadable" o "reader"
    reading: Reading | None


def is_text(reading: Reading) -> bool:
    """Si vino todo como texto, igual que en el papel. Un modelo puede devolver otra cosa."""
    if not isinstance(reading, Reading) or not isinstance(reading.taxes, tuple):
        return False
    rest = [value for name, value in reading._asdict().items() if name != "taxes"]
    return all(isinstance(tax, str) for tax in reading.taxes) and all(
        value is None or isinstance(value, str) for value in rest
    )


def review(
    data: bytes,
    reader: Reader,
    suppliers: Sequence[Supplier],
    seen: Seen,
    today: date,
    config: CheckConfig,
) -> Verdict:
    try:
        text = read_pdf(data)
    except PdfProblem:
        return Verdict(False, ("unreadable",), None)
    try:
        reading = reader(text)
    except Exception:  # noqa: BLE001 — se rompa lo que se rompa, la factura no se pierde
        return Verdict(False, ("reader",), None)
    if not is_text(reading):
        return Verdict(False, ("reader",), None)
    sha = hashlib.sha256(data).hexdigest()
    checks = run_checks(text, reading, suppliers, seen, sha, today, config)
    stopped_by = tuple(check.rule for check in checks if not check.ok)
    return Verdict(not stopped_by, stopped_by, reading)
