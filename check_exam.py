"""Comprueba que el examen se pueda rendir, sin mostrar nada de lo que dice.

    python check_exam.py

Mira que los PDF sean los mismos de cuando se cerró, que no compartan diseños con la práctica y que
cada respuesta esté impresa en su papel. No corrige a nadie: eso es de la etapa que sigue.
"""

from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from invoices.exams import Case, absent, check, load_cases, load_suppliers
from invoices.pdf import PdfProblem, read_pdf

EXAMS = Path(__file__).parent / "exams"
FOLDER = Path("data/p07")
CORES = 6


def unanswerable(case: Case) -> str | None:
    """Si a una factura le falta una respuesta en el papel. Las fotos no traen texto, a propósito."""
    try:
        missing = absent(case.truth, read_pdf((FOLDER / case.file).read_bytes()))
    except PdfProblem as problem:
        return None if case.trap == "scan" else f"{case.id}: no se puede leer ({problem.reason})"
    return f"{case.id}: no está en el papel: {', '.join(missing)}" if missing else None


def main() -> None:
    cases, practice = (load_cases(EXAMS / f"{name}.jsonl") for name in ("exam", "practice"))
    problems = check(cases, practice, load_suppliers(EXAMS / "suppliers.json"), FOLDER)
    if not problems:  # si falta un PDF, primero hay que arreglar eso
        with ProcessPoolExecutor(CORES) as pool:
            problems = [found for found in pool.map(unanswerable, cases, chunksize=5) if found]
    if problems:
        raise SystemExit("\n".join(["El examen tiene problemas:", *problems]))
    counts = ", ".join(f"{n} {name}" for name, n in Counter(c.layout for c in cases).items())
    print(f"El examen está bien: {len(cases)} facturas ({counts}).")


if __name__ == "__main__":
    main()
