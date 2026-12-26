"""El archivero: las facturas, lo que se leyó, los controles y quién hizo qué, en SQL.

Guarda y encuentra; no decide nada. En el circuito la base es Postgres, y en los tests, un archivo
SQLite. Hay dos cosas que se las exige a la base misma, para que valgan aunque el programa tenga un
error: no puede haber dos facturas aprobadas del mismo proveedor con el mismo número, y del historial
no se borra ni se cambia nada.
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from decimal import Decimal
from hashlib import sha256
from typing import Any, ClassVar, NamedTuple

from sqlalchemy import (
    DDL,
    JSON,
    DateTime,
    ForeignKey,
    Index,
    LargeBinary,
    Numeric,
    String,
    UniqueConstraint,
    create_engine,
    event,
    func,
    or_,
    select,
    text,
    update,
)
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column
from sqlalchemy.types import TypeDecorator

from .checks import Check, Reading, Seen, Supplier, compact, filled, invoice_key

STATES = ("received", "waiting", "approved", "rejected", "loaded")
SIGNED = ("approved", "loaded")  # ya tienen la firma: su número queda ocupado


class Money(TypeDecorator):
    """Un importe exacto. SQLite no tiene números exactos, así que ahí se guarda como texto."""

    impl = Numeric(18, 2)
    cache_ok = True

    def load_dialect_impl(self, dialect):
        return dialect.type_descriptor(String() if dialect.name == "sqlite" else self.impl)

    def process_bind_param(self, value, dialect):
        return str(value) if value is not None and dialect.name == "sqlite" else value

    def process_result_value(self, value, dialect):
        return None if value is None else Decimal(value)


class Moment(TypeDecorator):
    """Un instante, siempre en hora universal. SQLite se olvida de cuál es: acá se lo recuerda."""

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_result_value(self, value, dialect):
        return value.replace(tzinfo=UTC) if value is not None and value.tzinfo is None else value


class Base(DeclarativeBase):
    type_annotation_map: ClassVar = {Decimal: Money, datetime: Moment, dict: JSON, list: JSON}


class FileRow(Base):
    """El PDF tal como llegó. Si el mismo archivo llega dos veces, se guarda una."""

    __tablename__ = "files"
    sha: Mapped[str] = mapped_column(primary_key=True)
    data: Mapped[bytes] = mapped_column(LargeBinary)


class SupplierRow(Base):
    __tablename__ = "suppliers"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str]
    tax_id: Mapped[str]
    tax_key: Mapped[str] = mapped_column(unique=True)  # el número fiscal, solo letras y cifras
    currency: Mapped[str]
    account: Mapped[str | None]
    direct_debit: Mapped[bool]


class InvoiceRow(Base):
    """Un caso: un PDF que vino en un mail. Los datos que valen están solo si alguien la aprobó."""

    __tablename__ = "invoices"
    id: Mapped[int] = mapped_column(primary_key=True)
    mail_id: Mapped[str]
    sha: Mapped[str] = mapped_column(ForeignKey("files.sha"), index=True)
    file_name: Mapped[str]
    sender: Mapped[str]
    subject: Mapped[str]
    state: Mapped[str] = mapped_column(index=True)
    arrived: Mapped[datetime]
    today: Mapped[date]  # contra qué día se miran las fechas del papel
    noticed: Mapped[datetime | None]

    text: Mapped[str | None]  # lo escrito en el PDF
    photos: Mapped[list]  # las hojas que son solo una foto
    problem: Mapped[str | None]  # por qué no se pudo leer
    version: Mapped[int]  # cuántas lecturas tiene: la de la IA y las correcciones
    supplier_key: Mapped[str | None]
    number_key: Mapped[str | None]

    supplier_id: Mapped[int | None] = mapped_column(ForeignKey("suppliers.id"))
    number: Mapped[str | None]
    issued: Mapped[date | None]
    due: Mapped[date | None]
    net: Mapped[Decimal | None]
    taxes: Mapped[list | None]
    total: Mapped[Decimal | None]
    currency: Mapped[str | None]
    erp_id: Mapped[int | None]

    __table_args__ = (
        UniqueConstraint("mail_id", "sha", name="one_case_per_mail_and_file"),
        Index("cases_with_number", "supplier_key", "number_key"),
        Index(
            "one_signed_per_number",
            "supplier_key",
            "number_key",
            unique=True,
            postgresql_where=text("state IN ('approved', 'loaded')"),
            sqlite_where=text("state IN ('approved', 'loaded')"),
        ),
    )


class ReadingRow(Base):
    """Los diez datos como están impresos. La versión 1 es del lector; las demás, de personas."""

    __tablename__ = "readings"
    invoice_id: Mapped[int] = mapped_column(ForeignKey("invoices.id"), primary_key=True)
    version: Mapped[int] = mapped_column(primary_key=True)
    who: Mapped[str]
    made: Mapped[datetime]
    said: Mapped[dict]


class CheckRow(Base):
    """Cómo dieron los nueve controles sobre cada lectura."""

    __tablename__ = "checks"
    invoice_id: Mapped[int] = mapped_column(primary_key=True)
    version: Mapped[int] = mapped_column(primary_key=True)
    place: Mapped[int] = mapped_column(primary_key=True)
    rule: Mapped[str]
    ok: Mapped[bool]
    facts: Mapped[dict]


class HistoryRow(Base):
    """Quién hizo qué y cuándo. Solo se agrega."""

    __tablename__ = "history"
    id: Mapped[int] = mapped_column(primary_key=True)
    at: Mapped[datetime]
    invoice_id: Mapped[int | None] = mapped_column(index=True)
    who: Mapped[str]
    what: Mapped[str]
    facts: Mapped[dict]


for verb in ("UPDATE", "DELETE"):
    guard = f"""
        CREATE TRIGGER history_no_{verb.lower()} BEFORE {verb} ON history
        BEGIN SELECT RAISE(ABORT, 'the history only grows'); END"""
    event.listen(HistoryRow.__table__, "after_create", DDL(guard).execute_if(dialect="sqlite"))
for guard in (
    """CREATE OR REPLACE FUNCTION history_only_grows() RETURNS trigger LANGUAGE plpgsql AS
       $$ BEGIN RAISE EXCEPTION 'the history only grows'; END $$""",
    """CREATE TRIGGER history_only_grows BEFORE UPDATE OR DELETE OR TRUNCATE ON history
       FOR EACH STATEMENT EXECUTE FUNCTION history_only_grows()""",
):
    event.listen(HistoryRow.__table__, "after_create", DDL(guard).execute_if(dialect="postgresql"))


class Final(NamedTuple):
    """Los datos que valen: los que firmó alguien, ya pasados a números y fechas."""

    supplier_id: int
    number: str
    issued: date
    due: date | None
    net: Decimal
    taxes: tuple[Decimal, ...]
    total: Decimal
    currency: str


class Event(NamedTuple):
    at: datetime
    who: str
    what: str
    facts: dict


@dataclass(frozen=True)
class Case:
    """Un caso, con lo último que se leyó de él."""

    id: int
    sha: str
    file_name: str
    sender: str
    subject: str
    state: str
    arrived: datetime
    today: date
    noticed: datetime | None
    text: str | None
    photos: tuple[int, ...]
    problem: str | None
    version: int
    read_by: str | None
    reading: Reading | None
    final: Final | None
    erp_id: int | None
    history: tuple[Event, ...] = field(default=())


def now() -> datetime:
    return datetime.now(UTC)


def reading_from(said: Mapping[str, Any]) -> Reading:
    return Reading(**{**said, "taxes": tuple(said["taxes"])})


def keys_of(reading: Reading | None) -> dict[str, str | None]:
    """Con qué se reconoce esta factura si vuelve a llegar. Sin los dos datos, con nada."""
    if reading and filled(reading.tax_id) and filled(reading.number):
        supplier_key, number_key = invoice_key(reading.tax_id, reading.number)
        return {"supplier_key": supplier_key, "number_key": number_key}
    return {"supplier_key": None, "number_key": None}


class NumberTaken(Exception):
    """Ya hay una aprobada de ese proveedor con ese número. Lo dice la base."""


class Store:
    """La puerta de la base. Cada método es una sola transacción: se guarda todo o nada."""

    def __init__(self, url: str):
        self._engine = create_engine(url, pool_pre_ping=True)
        if self._engine.dialect.name == "sqlite":
            event.listen(self._engine, "connect", _strict_sqlite)
        Base.metadata.create_all(self._engine)

    def close(self) -> None:
        self._engine.dispose()

    # --- Lo que llega ---------------------------------------------------------------------------

    def has_file(self, data: bytes) -> bool:
        """Si ese mismo archivo ya entró alguna vez, en el mail que sea."""
        with Session(self._engine) as session:
            return session.get(FileRow, sha256(data).hexdigest()) is not None

    def add_case(
        self, data: bytes, mail_id: str, today: date, who: str = "n8n", **mail: str
    ) -> int:
        """Anota un PDF que llegó, antes de leerlo. Si ese mail ya lo había traído, da el mismo caso."""
        sha = sha256(data).hexdigest()
        same = select(InvoiceRow.id).where(InvoiceRow.mail_id == mail_id, InvoiceRow.sha == sha)
        for _ in range(3):  # si otro pedido igual gana de mano, en la vuelta siguiente ya está
            try:
                with Session(self._engine) as session, session.begin():
                    if found := session.scalar(same):
                        return found
                    if session.get(FileRow, sha) is None:
                        session.add(FileRow(sha=sha, data=data))
                        session.flush()
                    row = InvoiceRow(
                        mail_id=mail_id,
                        sha=sha,
                        state="received",
                        arrived=now(),
                        today=today,
                        photos=[],
                        version=0,
                        **mail,
                    )
                    session.add(row)
                    session.flush()
                    _write(session, row.id, who, "received", {"file": mail["file_name"]})
                    return row.id
            except IntegrityError:
                continue
        raise RuntimeError("no pude anotar la factura")

    def add_reading(
        self,
        case_id: int,
        who: str,
        reading: Reading | None,
        checks: Iterable[Check],
        *,
        text: str | None = None,
        photos: Sequence[int] = (),
        problem: str | None = None,
    ) -> bool:
        """Lo que sacó el lector. Vale una vez: si el caso ya estaba leído, no hace nada."""
        with Session(self._engine) as session, session.begin():
            changes = {
                "state": "waiting",
                "text": text,
                "photos": list(photos),
                "problem": problem,
                "version": 1,
                **keys_of(reading),
            }
            if not _move(session, case_id, "received", 0, changes):
                return False
            _save_reading(session, case_id, 1, who, reading, checks)
            facts = {"problem": problem} if problem else {}
            _write(session, case_id, who, "read", facts)
            return True

    def notice(self, case_id: int) -> None:
        """Anota que ya se avisó por mail. La segunda vez no cambia nada."""
        with Session(self._engine) as session, session.begin():
            row = session.get(InvoiceRow, case_id)
            if row and row.noticed is None:
                row.noticed = now()
                _write(session, case_id, "n8n", "noticed", {})

    # --- Lo que se decide -----------------------------------------------------------------------

    def approve(
        self,
        case_id: int,
        version: int,
        who: str,
        reading: Reading,
        checks: Sequence[Check],
        final: Final,
        facts: dict,
    ) -> bool:
        """La firma. `False` si alguien decidió o corrigió antes."""
        values = final._asdict() | {"taxes": [str(tax) for tax in final.taxes]}
        try:
            with Session(self._engine) as session, session.begin():
                changes = {"state": "approved", "version": version + 1}
                if not _move(
                    session, case_id, "waiting", version, changes | keys_of(reading) | values
                ):
                    return False
                _save_reading(session, case_id, version + 1, who, reading, checks)
                _write(session, case_id, who, "approved", facts)
        except IntegrityError as error:
            raise NumberTaken from error
        return True

    def reject(self, case_id: int, version: int, who: str, reason: str) -> bool:
        with Session(self._engine) as session, session.begin():
            if not _move(session, case_id, "waiting", version, {"state": "rejected"}):
                return False
            _write(session, case_id, who, "rejected", {"reason": reason})
            return True

    def load(self, case_id: int, version: int, erp_id: int) -> bool:
        with Session(self._engine) as session, session.begin():
            changes = {"state": "loaded", "erp_id": erp_id}
            if not _move(session, case_id, "approved", version, changes):
                return False
            _write(session, case_id, "n8n", "loaded", {"erp_id": erp_id})
            return True

    def write(self, case_id: int | None, who: str, what: str, facts: dict) -> None:
        """Un renglón más en el historial."""
        with Session(self._engine) as session, session.begin():
            _write(session, case_id, who, what, facts)

    # --- Los proveedores ------------------------------------------------------------------------

    def suppliers(self) -> dict[int, Supplier]:
        with Session(self._engine) as session:
            rows = session.scalars(select(SupplierRow).order_by(SupplierRow.id))
            return {
                row.id: Supplier(row.name, row.tax_id, row.currency, row.account, row.direct_debit)
                for row in rows
            }

    def add_supplier(self, who: str, supplier: Supplier) -> int | None:
        """Da de alta un proveedor. `None` si ya hay uno con ese número fiscal."""
        try:
            with Session(self._engine) as session, session.begin():
                row = SupplierRow(**supplier._asdict(), tax_key=compact(supplier.tax_id))
                session.add(row)
                session.flush()
                facts = {"supplier": row.id, **supplier._asdict()}
                _write(session, None, who, "supplier_added", facts)
                return row.id
        except IntegrityError:
            return None

    def change_account(self, supplier_id: int, who: str, account: str) -> bool:
        with Session(self._engine) as session, session.begin():
            row = session.get(SupplierRow, supplier_id, with_for_update=True)
            if row is None:
                return False
            facts = {"supplier": supplier_id, "before": row.account, "now": account}
            row.account = account
            _write(session, None, who, "account_changed", facts)
            return True

    # --- Encontrar ------------------------------------------------------------------------------

    def seen_before(self, case: Case, reading: Reading | None) -> Seen:
        """Con qué casos choca este: los que llegaron antes, y los que ya tienen firma.

        Los rechazados no cuentan. Y mirar solo para atrás evita que dos iguales se frenen entre sí.
        """
        keys = keys_of(reading)
        same_number = (InvoiceRow.supplier_key == keys["supplier_key"]) & (
            InvoiceRow.number_key == keys["number_key"]
        )
        query = (
            select(InvoiceRow.id, InvoiceRow.sha, InvoiceRow.supplier_key, InvoiceRow.number_key)
            .where(
                InvoiceRow.id != case.id,
                InvoiceRow.state != "rejected",
                or_(InvoiceRow.id < case.id, InvoiceRow.state.in_(SIGNED)),
                or_(InvoiceRow.sha == case.sha, same_number),
            )
            .order_by(InvoiceRow.id.desc())  # el más viejo queda último, y es el que se muestra
        )
        seen = Seen()
        with Session(self._engine) as session:
            for other in session.execute(query):
                if other.sha == case.sha:
                    seen.files[other.sha] = str(other.id)
                if other.number_key is not None:
                    seen.numbers[(other.supplier_key, other.number_key)] = str(other.id)
        return seen

    def case(self, case_id: int) -> Case | None:
        with Session(self._engine) as session:
            row = session.get(InvoiceRow, case_id)
            return _case(session, row, whole=True) if row else None

    def cases(self, states: Sequence[str] = STATES, most: int = 200) -> list[Case]:
        """Los casos en esos estados, el más nuevo primero y sin su historial."""
        query = select(InvoiceRow).where(InvoiceRow.state.in_(states))
        with Session(self._engine) as session:
            rows = session.scalars(query.order_by(InvoiceRow.id.desc()).limit(most)).all()
            return [_case(session, row) for row in rows]

    def count(self) -> dict[str, int]:
        query = select(InvoiceRow.state, func.count()).group_by(InvoiceRow.state)
        with Session(self._engine) as session:
            return dict.fromkeys(STATES, 0) | {
                state: many for state, many in session.execute(query)
            }

    def pdf(self, case_id: int) -> bytes | None:
        query = select(FileRow.data).join(InvoiceRow, InvoiceRow.sha == FileRow.sha)
        with Session(self._engine) as session:
            return session.scalar(query.where(InvoiceRow.id == case_id))

    def checks(self, case_id: int, version: int) -> list[Check]:
        """Los controles como dieron en ese momento."""
        query = select(CheckRow).where(CheckRow.invoice_id == case_id, CheckRow.version == version)
        with Session(self._engine) as session:
            rows = session.scalars(query.order_by(CheckRow.place))
            return [Check(row.rule, row.ok, row.facts) for row in rows]


def _strict_sqlite(connection, _) -> None:
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA busy_timeout = 5000")


def _move(session: Session, case_id: int, state: str, version: int, changes: dict) -> bool:
    """Cambia un caso solo si sigue como lo vimos: si dos personas deciden a la vez, gana una."""
    seen_as = (InvoiceRow.id == case_id, InvoiceRow.state == state, InvoiceRow.version == version)
    return session.execute(update(InvoiceRow).where(*seen_as).values(**changes)).rowcount == 1


def _write(session: Session, case_id: int | None, who: str, what: str, facts: dict) -> None:
    session.add(HistoryRow(at=now(), invoice_id=case_id, who=who, what=what, facts=facts))


def _save_reading(
    session: Session,
    case_id: int,
    version: int,
    who: str,
    reading: Reading | None,
    checks: Iterable[Check],
) -> None:
    if reading is not None:
        said = reading._asdict() | {"taxes": list(reading.taxes)}
        session.add(ReadingRow(invoice_id=case_id, version=version, who=who, made=now(), said=said))
    for place, check in enumerate(checks):
        session.add(CheckRow(invoice_id=case_id, version=version, place=place, **check._asdict()))


def _case(session: Session, row: InvoiceRow, whole: bool = False) -> Case:
    last = session.get(ReadingRow, (row.id, row.version))
    events = ()
    if whole:
        query = select(HistoryRow).where(HistoryRow.invoice_id == row.id).order_by(HistoryRow.id)
        events = tuple(Event(e.at, e.who, e.what, e.facts) for e in session.scalars(query))
    final = None
    if row.supplier_id is not None:
        values = {name: getattr(row, name) for name in Final._fields}
        final = Final(**values | {"taxes": tuple(Decimal(tax) for tax in row.taxes)})
    return Case(
        id=row.id,
        sha=row.sha,
        file_name=row.file_name,
        sender=row.sender,
        subject=row.subject,
        state=row.state,
        arrived=row.arrived,
        today=row.today,
        noticed=row.noticed,
        text=row.text,
        photos=tuple(row.photos),
        problem=row.problem,
        version=row.version,
        read_by=last.who if last else None,
        reading=reading_from(last.said) if last else None,
        final=final,
        erp_id=row.erp_id,
        history=events,
    )
