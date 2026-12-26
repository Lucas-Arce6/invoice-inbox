"""Baja las facturas públicas que se usan para practicar y para el examen.

    python get_data.py

Son 180 facturas sueltas de IDSEM (unos 80 MB), que quedan en `data/p07/idsem/`, fuera de git. Lo que
ya está no se baja de nuevo. Al final comprueba, sin mostrar ningún texto, que los importes de cada
una sumen y que traiga impresos todos los datos obligatorios.
"""

import http.client
import json
import time
import urllib.error
import urllib.request
from collections.abc import Iterable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pypdf

from invoices.idsem import (
    EXAM,
    FILES,
    PRACTICE,
    REQUIRED,
    SIZE,
    URL,
    DataError,
    Entry,
    Fetch,
    pick,
    printed_codes,
    read_file,
    read_index,
    truth_from,
)

FOLDER = Path("data/p07/idsem")
PER_LAYOUT = {layout: 20 for layout in PRACTICE} | {layout: 40 for layout in EXAM}
AT_ONCE = 6
TRIES = 6


def fetch(first: int, last: int) -> bytes:
    """Trae un pedazo del zip. Si el servidor pide esperar o se corta, espera y vuelve a pedir."""
    request = urllib.request.Request(URL, headers={"Range": f"bytes={first}-{last}"})
    for attempt in range(TRIES):
        wait = 2.0**attempt
        try:
            with urllib.request.urlopen(request, timeout=60) as answer:
                if answer.status != 206:  # mandaría el zip entero, desde el principio
                    raise DataError("el servidor no deja leer de a pedazos")
                return answer.read()
        except urllib.error.HTTPError as error:
            if error.code != 429 and error.code < 500:
                raise DataError(f"el servidor contestó {error.code}") from error
            wait = max(wait, float(error.headers.get("Retry-After") or 0))
        except (OSError, http.client.HTTPException):  # se cortó a la mitad, o tardó de más
            pass
        if attempt < TRIES - 1:
            time.sleep(min(wait, 90))
    raise DataError("el servidor no contesta: probá de nuevo más tarde")


def save(path: Path, data: bytes) -> None:
    """Escribe a un archivo temporal y recién al final le pone su nombre: nunca queda uno a medias."""
    path.parent.mkdir(parents=True, exist_ok=True)
    draft = path.with_name(path.name + ".tmp")
    try:
        draft.write_bytes(data)
        draft.replace(path)
    finally:
        draft.unlink(missing_ok=True)


def load_index(fetch: Fetch, size: int, path: Path) -> list[Entry]:
    """El índice del zip: la primera vez se baja (28 MB) y después se lee de acá."""
    if not path.exists():
        entries = read_index(fetch, size)
        save(path, json.dumps(entries).encode("utf-8"))
    return [Entry(*row) for row in json.loads(path.read_text("utf-8"))]


def local_path(folder: Path, name: str) -> Path:
    """ "idsem/training/template1/Invoice0002.pdf" se guarda en "template1/Invoice0002.pdf"."""
    return folder.joinpath(*Path(name).parts[-2:])


def download(fetch: Fetch, entries: Iterable[Entry], stems: Iterable[str], folder: Path) -> int:
    """Baja los tres archivos de cada factura, de a varios a la vez. Devuelve cuántos bajó."""
    places = {entry.name: entry for entry in entries}
    names = [stem + end for stem in stems for end in FILES]
    missing = [name for name in names if not local_path(folder, name).exists()]

    def bring(name: str) -> None:
        save(local_path(folder, name), read_file(fetch, places[name]))

    with ThreadPoolExecutor(AT_ONCE) as pool:
        list(pool.map(bring, missing))  # list() hace que un error no pase en silencio
    return len(missing)


def check(stem: str, folder: Path) -> list[str]:
    """Qué le falta a una factura para servir. Nombra códigos, nunca lo que dice."""
    labels = json.loads(local_path(folder, stem + ".json").read_text("utf-8"))
    truth = truth_from(labels)
    problems = []
    if truth.net + sum(truth.taxes) != truth.total:
        problems.append("los importes no suman")
    pages = pypdf.PdfReader(local_path(folder, stem + "_ann.pdf")).pages
    if missing := REQUIRED - printed_codes("\n".join(page.extract_text() for page in pages)):
        problems.append(f"no trae impreso {', '.join(sorted(missing))}")
    return problems


def main() -> None:
    try:
        entries = load_index(fetch, SIZE, FOLDER / "index.json")
        stems = [s for layout, count in PER_LAYOUT.items() for s in pick(entries, layout, count)]
        print(f"Bajando {len(stems)} facturas (lo que ya está no se baja de nuevo)...", flush=True)
        print(f"Bajé {download(fetch, entries, stems, FOLDER)} archivos.", flush=True)
        failed = {stem: found for stem in stems if (found := check(stem, FOLDER))}
    except DataError as error:
        raise SystemExit(f"No pude: {error}") from None
    for stem, found in failed.items():
        print(f"  {stem}: {'; '.join(found)}")
    print(f"{len(stems) - len(failed)} de {len(stems)} facturas están completas y suman.")
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
