"""Los tres lectores del circuito: el modelo en la placa, las reglas a mano y las lecturas grabadas.

Todos hacen lo mismo: reciben el texto del papel y devuelven los diez datos como están impresos.
"""

import json
import logging
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path

from .checks import Reading
from .desk import Reader
from .reader import ReaderError
from .store import Store, reading_from

SAMPLES = Path(__file__).resolve().parents[1] / "samples"
RECORDED = SAMPLES / "readings.jsonl"
READERS = ("ai", "rules", "recorded")
log = logging.getLogger("inbox")


def text_key(text: str) -> str:
    """La huella del texto de una factura."""
    return sha256(text.encode()).hexdigest()


def recorded_reader(path: Path = RECORDED) -> Reader:
    """Repite lo que leyó el modelo de las facturas de muestra. Otra factura no la puede leer."""
    rows = (json.loads(line) for line in path.read_text("utf-8").splitlines())
    known = {row["text"]: row["reading"] for row in rows}

    def read(text: str) -> Reading:
        said = known.get(text_key(text))
        if said is None:
            raise ReaderError("no hay una lectura grabada de esta factura")
        return reading_from(said)

    return read


def rules_reader(store: Store) -> Reader:
    """Las reglas a mano, con los proveedores que haya en ese momento."""
    from .rules import rules_reader as rules_for

    return lambda text: rules_for(list(store.suppliers().values()))(text)


def ai_reader() -> Reader:
    """El modelo en la placa, de a una factura."""
    from .local import LocalConfig, LocalModel  # carga PyTorch: solo cuando hace falta
    from .reader import read_all

    model = LocalModel(LocalConfig())

    def read(text: str) -> Reading:
        reading = read_all([text], model)[0].reading
        if reading is None:
            raise ReaderError("el modelo no contestó algo que se entienda")
        return reading

    return read


class Later:
    """Un lector que se está preparando. Cargar el modelo tarda, y mientras tanto ya se puede recibir:
    quien pida una lectura espera a que esté listo."""

    def __init__(self, load: Callable[[], Reader], failed: Callable[[BaseException], None]):
        self._pool = ThreadPoolExecutor(1)
        self._ready = self._pool.submit(load)
        self._ready.add_done_callback(lambda f: f.exception() and failed(f.exception()))

    def then(self, work: Callable[[], object]) -> None:
        """Algo para hacer cuando esté listo, sin que nadie lo espere. Si falla, queda en el registro."""

        def run() -> None:
            if self._ready.exception():
                return
            try:
                work()
            except Exception:
                log.exception("Falló lo que esperaba al lector")

        self._pool.submit(run)

    @property
    def ready(self) -> bool:
        return self._ready.done() and self._ready.exception() is None

    def __call__(self, text: str) -> Reading:
        return self._ready.result()(text)


def open_one(name: str, store: Store) -> Reader:
    match name:
        case "ai":
            return ai_reader()
        case "rules":
            return rules_reader(store)
        case "recorded":
            return recorded_reader()
    raise ValueError(f"no conozco al lector {name!r}")
