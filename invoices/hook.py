"""Avisarle a n8n que una factura ya tiene firma, para que la cargue.

Es el único llamado que sale de Python. Si n8n no contesta no pasa nada grave: la factura sigue
aprobada en la base, y el recordatorio de cada día la vuelve a mandar.
"""

import logging
import time
from collections.abc import Callable
from threading import Thread

import httpx

from .store import Store

log = logging.getLogger(__name__)
WAITS = (0, 2, 8)  # segundos antes de cada intento


def n8n_caller(
    url: str, key: str, store: Store, client: httpx.Client | None = None, waits=WAITS
) -> Callable[[int], Thread]:
    """Una función que avisa sin hacer esperar a quien firmó."""
    client = client or httpx.Client(timeout=10)

    def call(case_id: int) -> None:
        for wait in waits:
            time.sleep(wait)
            try:
                client.post(
                    url, json={"id": case_id}, headers={"X-Api-Key": key}
                ).raise_for_status()
                return
            except httpx.HTTPError as error:
                log.warning("n8n no tomó el caso %s: %s", case_id, type(error).__name__)
        store.write(case_id, "inbox", "n8n_did_not_answer", {})

    def fire(case_id: int) -> Thread:
        thread = Thread(target=call, args=(case_id,), daemon=True)
        thread.start()
        return thread

    return fire
