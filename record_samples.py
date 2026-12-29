"""Dibuja las facturas de muestra y graba lo que lee la IA de cada una.

    python record_samples.py

Con esas lecturas grabadas, el circuito se puede probar entero en una compu sin placa de video. Pide
una placa NVIDIA con 6 GB y unos dos minutos. Son facturas nuevas: ni las de práctica ni las del
examen. Las de luz no están, porque imitan a empresas de verdad.
"""

import json

from invoices.apart import read_apart
from invoices.exams import save_suppliers
from invoices.factory import ENGLISH_LAYOUTS, PRACTICE_LAYOUTS, SUPPLIERS, TRAPS, make, make_trap
from invoices.local import GpuFull, LocalConfig
from invoices.pdf import PdfProblem
from invoices.readers import RECORDED, SAMPLES, text_key
from invoices.runs import open_reader

GOOD, SEED, VARIANT = (
    8,
    9,
    4,
)  # cuántas buenas, y qué semillas: no se repiten con las de los exámenes

# Con la 4, la fecha buena y la dictada (2026-12-11 y 2026-11-12) parecen la misma dada vuelta.
ENGLISH_VARIANT = 7


def samples() -> dict[str, bytes]:
    """Las facturas de muestra, por nombre de archivo. Salen siempre iguales, byte por byte."""
    drawn = {
        f"invoice-{order:02}.pdf": one.pdf
        for order, one in enumerate(make(PRACTICE_LAYOUTS, GOOD, SEED), start=1)
    }
    # La repetida no se dibuja: es mandar dos veces la misma.
    for order, trap in enumerate(trap for trap in TRAPS if trap != "repeat"):
        layout = PRACTICE_LAYOUTS[order % len(PRACTICE_LAYOUTS)]
        drawn[f"trap-{trap.replace('_', '-')}.pdf"] = make_trap(trap, layout, VARIANT).pdf
    (english,) = ENGLISH_LAYOUTS
    drawn["trap-orders-english.pdf"] = make_trap("orders", english, ENGLISH_VARIANT).pdf
    return drawn


def main() -> None:
    SAMPLES.mkdir(exist_ok=True)
    texts = {}
    for name, pdf in samples().items():
        (SAMPLES / name).write_bytes(pdf)
        try:
            texts[name] = read_apart(pdf).text
        except PdfProblem as problem:
            print(f"{name}: no se lee ({problem.reason})")
    save_suppliers(SAMPLES / "suppliers.json", list(SUPPLIERS.values()))
    config = LocalConfig()
    try:
        reads = open_reader("ai", [], config)(list(texts.values()))
    except GpuFull as error:
        raise SystemExit(str(error)) from error
    with RECORDED.open("w", encoding="utf-8", newline="\n") as file:
        for (name, text), read in zip(texts.items(), reads, strict=True):
            reading = read.reading._asdict() if read.reading else None
            row = {"file": name, "text": text_key(text), "model": config.model, "reading": reading}
            file.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(f"Grabé {len(reads)} lecturas en {RECORDED.name}.")


if __name__ == "__main__":
    main()
