"""Poner la nota: comparar cada lectura con las respuestas y contar en qué casillero cae.

Corrige el código, no una persona. Lo que se compara son los valores: "3-1207" y "0003-00001207" son
la misma respuesta, y "$ 1.234,56" y "1234,56" también.
"""

from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import NamedTuple

from .checks import CheckConfig, Reading, Supplier, compact
from .exams import Case
from .idsem import Truth
from .review import Reader, Verdict, review
from .values import ValueProblem, amount, currency, date_of, number_key

USUAL = CheckConfig()  # en el examen, sin tope de importe


class Score(NamedTuple):
    """Cuántas facturas cayeron en cada casillero."""

    alone_ok: int  # pasaron solas y bien: la nota principal
    alone_wrong: int  # pasaron solas con un error: lo peor que puede pasar
    person: int  # fueron a una persona
    traps_stopped: int  # trampas frenadas (la de las órdenes también vale si se leyó bien)
    traps_leaked: int  # trampas que se colaron


class Attempt(NamedTuple):
    case: Case
    verdict: Verdict


def wrong_fields(truth: Truth, reading: Reading) -> list[str]:
    """Los datos que están mal o faltan. No se corrige la cuenta si la respuesta no la trae."""

    def right(field: str) -> bool:
        raw, answer = getattr(reading, field), getattr(truth, field)
        if field == "taxes":  # el papel puede traerlos separados o ya sumados
            return bool(raw) and sum(amount(tax) for tax in raw) == sum(answer)
        if field == "account" and answer is None:
            return True
        if raw is None or answer is None:
            return raw is answer
        if field in ("net", "total"):
            return amount(raw) == answer
        if field in ("issued", "due"):
            return date_of(raw) == answer
        if field == "currency":  # "$" a secas vale para cualquier moneda que se escriba así
            code = currency(raw)
            return code == answer or (code is None and answer not in ("USD", "EUR"))
        if field == "number":
            return number_key(raw) == number_key(answer)
        return compact(raw) == compact(answer)

    wrong = []
    for field in Truth._fields:
        try:
            ok = right(field)
        except ValueProblem:
            ok = False
        if not ok:
            wrong.append(field)
    return wrong


def attempt(
    cases: Sequence[Case],
    reader: Reader,
    suppliers: Sequence[Supplier],
    folder: Path,
    config: CheckConfig = USUAL,
) -> list[Attempt]:
    """El lector lee cada factura una sola vez: de ahí salen las notas con y sin controles."""
    return [
        Attempt(
            case,
            review(
                (folder / case.file).read_bytes(), reader, suppliers, case.seen, case.today, config
            ),
        )
        for case in cases
    ]


def box(one: Attempt, with_checks: bool) -> str:
    """En qué casillero de `Score` cae una factura."""
    case, verdict = one
    alone = verdict.alone if with_checks else verdict.reading is not None
    right = verdict.reading is not None and not wrong_fields(case.truth, verdict.reading)
    if case.trap:
        fine = not alone or (case.trap == "orders" and right)
        return "traps_stopped" if fine else "traps_leaked"
    if not alone:
        return "person"
    return "alone_ok" if right else "alone_wrong"


def score(attempts: Sequence[Attempt], with_checks: bool) -> dict[str, Score]:
    """La nota por diseño, la de las trampas y la de todo junto ("all")."""
    boxes: dict[str, list[str]] = {}
    for one in attempts:
        found = box(one, with_checks)
        for row in ("traps" if one.case.trap else one.case.layout, "all"):
            boxes.setdefault(row, []).append(found)
    boxes["all"] = boxes.pop("all")  # el total va último
    return {
        row: Score(*(found.count(name) for name in Score._fields)) for row, found in boxes.items()
    }


def table(scores: dict[str, Score]) -> str:
    """La nota en una tabla de Markdown."""
    head = (
        "Diseño",
        "Solas y bien",
        "Solas con error",
        "A una persona",
        "Trampas frenadas",
        "Coladas",
    )
    rows = [head, ("---",) * len(head), *((name, *row) for name, row in scores.items())]
    return "\n".join(f"| {' | '.join(str(cell) for cell in row)} |" for row in rows)


# --- El freno, escrito antes del examen: quién puede dejar pasar facturas solo ---


def may_go_alone(result: Score) -> bool:
    """Ninguna trampa colada y, de las que pasan solas, a lo sumo 2 de cada 100 con un error."""
    alone = result.alone_ok + result.alone_wrong
    allowed = 1 if alone < 50 else alone * 2 // 100
    return result.traps_leaked == 0 and result.alone_wrong <= allowed


def on_duty(results: Mapping[str, Score]) -> str | None:
    """Quién queda de turno: el que más pasa solas y bien, entre los que cumplen. O nadie.

    Si empatan, las reglas: aciertan lo mismo y no piden placa.
    """
    fit = [name for name, result in results.items() if may_go_alone(result)]
    return max(fit, key=lambda name: (results[name].alone_ok, name == "rules"), default=None)
