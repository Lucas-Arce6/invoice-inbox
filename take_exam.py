"""Un lector rinde el examen, una sola vez.

    python take_exam.py --reader rules
    python take_exam.py --reader ai              # pide una placa NVIDIA
    python take_exam.py --reader ai --rehearsal  # ensayo, con la práctica

Las lecturas quedan en `exams/results/`. Si se corta, el mismo comando sigue desde la última guardada,
sin releer ninguna. La nota la pone grade_exam.py.
"""

import argparse
from collections.abc import Sequence
from pathlib import Path

from invoices.exams import check, load_cases, load_suppliers
from invoices.local import GpuFull, LocalConfig
from invoices.runs import Run, RunError, card_for, open_reader, saved_at, take

EXAMS = Path(__file__).parent / "exams"
FOLDER = Path("data/p07")
READERS = ("rules", "ai")
CORES = 6


def main(raw: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Un lector rinde el examen, una sola vez.")
    parser.add_argument("--reader", choices=READERS, required=True)
    parser.add_argument("--rehearsal", action="store_true", help="ensaya con la práctica")
    args = parser.parse_args(raw)

    paper = EXAMS / ("practice.jsonl" if args.rehearsal else "exam.jsonl")
    cases, suppliers = load_cases(paper), load_suppliers(EXAMS / "suppliers.json")
    if not args.rehearsal:
        practice = load_cases(EXAMS / "practice.jsonl")
        if problems := check(cases, practice, suppliers, FOLDER):
            raise SystemExit("\n".join(["Este no es el examen que se cerró:", *problems]))
    config = LocalConfig() if args.reader == "ai" else None
    path = saved_at(args.reader, EXAMS, args.rehearsal)
    try:
        run = Run(path, card_for(args.reader, paper, config))
    except RunError as error:
        raise SystemExit(f"{error}. Cada lector rinde una vez.") from error
    if all(case.id in run.lines for case in cases):
        print(f"{args.reader} ya rindió: {len(run.lines)} facturas en {path.name}.")
        return
    try:
        take(
            cases,
            open_reader(args.reader, suppliers, config),
            run,
            FOLDER,
            cores=CORES,
            tell=lambda done, total: print(f"  {done} de {total}", flush=True),
        )
    except GpuFull as error:
        raise SystemExit(f"{error} Lo leído quedó guardado: el mismo comando sigue.") from error
    print(f"{args.reader} terminó: {len(run.lines)} facturas en {path.name}.")


if __name__ == "__main__":
    main()
