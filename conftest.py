"""Configuración de pytest para el Proyecto 7.

Que este archivo exista hace que pytest agregue esta carpeta al path: así los tests pueden hacer
`import invoices`.
"""

import os

import pytest


@pytest.fixture(autouse=True)
def run_in_a_scratch_folder(tmp_path, monkeypatch):
    """Cada test corre parado en su propia carpeta temporal.

    Los programas guardan en rutas relativas a donde se los corre (`data/p07/`): así un test nunca
    pisa facturas de verdad.
    """
    monkeypatch.chdir(tmp_path)


@pytest.fixture
def store(tmp_path):
    """Una base vacía: un archivo SQLite o, si `P07_TEST_DB` dice cuál, un Postgres de verdad.

    Ojo: en ese Postgres borra las tablas del proyecto. Tiene que ser uno solo para los tests.
    """
    from sqlalchemy import create_engine, event
    from sqlalchemy.engine import Engine

    from invoices.store import Base, Store

    def hurry(connection, _):
        """Que no espere al disco en cada guardado: es una base que se tira al terminar el test."""
        if type(connection).__module__.startswith("sqlite3"):
            connection.execute("PRAGMA synchronous = OFF")

    event.listen(Engine, "connect", hurry)
    url = os.environ.get("P07_TEST_DB")
    if url:
        engine = create_engine(url)
        Base.metadata.drop_all(engine)
        engine.dispose()
    opened = Store(url or f"sqlite:///{(tmp_path / 'desk.db').as_posix()}")
    yield opened
    opened.close()
    event.remove(Engine, "connect", hurry)
