"""El escritorio: qué pasa con cada factura, desde que llega hasta que queda cargada.

Acá se decide todo. n8n trae los mails, manda los avisos y lleva las aprobadas a Dolibarr, pero no
sabe cuándo corresponde: lo pregunta. El camino de un caso es

    received -> waiting -> approved -> loaded
                       \\-> rejected

De fábrica ninguna pasa sola: en el examen a la IA se le coló una trampa, así que completa el
formulario y firma siempre una persona.
"""

import logging
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date
from hashlib import sha256
from threading import Lock

from .apart import Pages, read_apart
from .checks import (
    Check,
    CheckConfig,
    Reading,
    Supplier,
    compact,
    find_supplier,
    run_checks,
)
from .erp import CURRENCIES, NUMBER, differences, entry_for
from .missed import Attached, MailboxError
from .pdf import PdfProblem
from .review import is_text
from .store import Case, Final, NumberTaken, Store
from .values import ValueProblem, amount, currency, date_of, same_text
from .words import clean, explained, notice, reasons, reminder, summary, title

log = logging.getLogger(__name__)

EMPTY = Reading(None, None, None, None, None, None, (), None, None, None)
CHECKS = "the checks"  # quién firma cuando pasa sola

type Reader = Callable[[str], Reading]


@dataclass(frozen=True)
class DeskConfig:
    let_alone: bool = False  # si las que pasan los nueve controles se aprueban sin una persona
    checks: CheckConfig = field(default_factory=CheckConfig)
    reviewers: tuple[str, ...] = (
        "Ana",
        "Bruno",
    )  # es un registro de quién firma, no una contraseña
    today: date | None = None  # para las facturas de muestra, que son de una fecha fija
    link: str = "http://127.0.0.1:8070"


class Refused(Exception):
    """No se puede hacer lo que pidieron. `reason` es una palabra fija, y `facts`, los detalles."""

    def __init__(self, reason: str, **facts: object):
        super().__init__(reason)
        self.reason, self.facts = reason, facts


class Desk:
    def __init__(
        self,
        store: Store,
        reader: Reader,
        reader_name: str,
        fire: Callable[[int], None],
        config: DeskConfig = DeskConfig(),
        open_pdf: Callable[[bytes], Pages] = read_apart,
        mailbox: Callable[[], Iterable[Attached | None]] = tuple,
    ):
        self.store, self.config, self._open_pdf = store, config, open_pdf
        self._reader, self.reader_name, self._fire = reader, reader_name, fire
        self._mailbox = mailbox
        self._one_at_a_time = Lock()  # en la placa entra una lectura por vez

    # --- Lo que pide n8n ------------------------------------------------------------------------

    def take_in(
        self,
        data: bytes,
        file_name: str,
        mail_id: str,
        sender: str,
        subject: str,
        who: str = "n8n",
    ) -> dict:
        """Un PDF que llegó. Se anota antes de leerlo: si algo se corta en el medio, no se pierde."""
        case_id = self.store.add_case(
            data,
            sha256(mail_id.encode()).hexdigest(),  # lo escribe el que manda: así siempre mide igual
            self.config.today or date.today(),
            who,
            file_name=clean(file_name),
            sender=clean(sender),
            subject=clean(subject),
        )
        self._read(case_id)
        case = self._case(case_id)
        checks = self.checks(case)
        return {
            "id": case.id,
            "state": case.state,
            "notify": case.state == "waiting" and case.noticed is None,
            "notice": notice(case, checks, self.link(case_id)),
        }

    def noticed(self, case_id: int) -> None:
        self._case(case_id)
        self.store.notice(case_id)

    def entry(self, case_id: int) -> dict:
        """Lo que hay que cargar en Dolibarr. Si ya está cargada, `go` dice que no hay nada que hacer."""
        case = self._case(case_id)
        if case.state == "loaded":
            return {"id": case_id, "go": False}
        if case.state != "approved":
            raise Refused("not_approved", state=case.state)
        supplier = self.store.suppliers()[case.final.supplier_id]
        return {"id": case_id, "go": True, **entry_for(case_id, case.final, supplier)}

    def loaded(self, case_id: int, saved: Mapping) -> dict:
        """n8n cuenta qué quedó en Dolibarr. Solo se da por cargada si es lo que se firmó."""
        case = self._case(case_id)
        if case.state == "loaded" and case.erp_id == saved["id"]:
            return self.show(case_id)
        if case.state != "approved":
            raise Refused("not_approved", state=case.state)
        if wrong := differences(case.final, saved):
            facts = {"erp_id": saved["id"], "differs_in": wrong}
            self.store.write(case_id, "n8n", "load_refused", facts)
            raise Refused("does_not_match", **facts)
        if not self.store.load(case_id, case.version, saved["id"]):
            raise Refused("changed")
        return self.show(case_id)

    def daily_check(self) -> dict:
        """Lo que quedó a medio camino: lo que hay en la casilla y nunca entró, lo que espera a una
        persona y lo aprobado que no llegó a Dolibarr."""
        missed, unopened, looked = 0, 0, True
        try:
            for one in self._mailbox():
                if one is None:
                    unopened += 1
                elif not self.store.has_file(one.data):
                    self.take_in(*one, who="daily check")
                    missed += 1
        except MailboxError:
            log.exception("No pude mirar la casilla")
            looked = False
        count = self.store.count()
        approved = [case.id for case in self.store.cases(["approved"])]
        waiting = count["waiting"] + count["received"]
        link = f"{self.config.link}/invoices"
        mail = reminder(waiting, len(approved), link, missed, unopened, looked)
        return {
            "missed": missed,
            "waiting": waiting,
            "approved": approved,
            "notify": mail is not None,
            "notice": mail,
        }

    # --- Lo que hace la persona -----------------------------------------------------------------

    def try_out(self, case_id: int, version: int, values: Mapping[str, object]) -> dict:
        """Cómo quedaría con esas correcciones, sin guardar nada. `blocked` es lo que no se arregla
        confirmando: con eso no se puede firmar."""
        case = self._waiting(case_id, version)
        reading = (case.reading or EMPTY)._replace(**values)
        checks = self.checks(case, reading)
        blocked = None
        try:
            settle(reading, *self._supplier_to_sign(reading, checks))
        except Refused as error:
            blocked = {"reason": error.reason, **error.facts}
        return {"checks": [explained(check) for check in checks], "blocked": blocked}

    def approve(
        self,
        case_id: int,
        by: str,
        version: int,
        values: Mapping[str, object] | None = None,
        confirmed: Collection[str] = (),
        read: Mapping[str, str] | None = None,
        unseen: Collection[str] = (),
    ) -> dict:
        """La firma. `values` son las correcciones, y `confirmed`, los controles que asume quien firma.

        `read` es el motivo que leyó en cada uno: si mientras tanto pasó a ser otro, no vale. `unseen`
        son los datos que la página no pudo ver en el papel: queda anotado que igual los dio por buenos.
        """
        self._known(by)
        case = self._waiting(case_id, version)
        values = values or {}
        reading = (case.reading or EMPTY)._replace(**values)
        checks = self.checks(case, reading)
        failed = {check.rule: explained(check)["why"] for check in checks if not check.ok}
        supplier_id, supplier = self._supplier_to_sign(reading, checks)
        read = read or {}
        if left := [
            rule
            for rule, now in failed.items()
            if rule not in confirmed or read.get(rule, now) != now
        ]:
            raise Refused("unconfirmed", rules=left)
        final = settle(reading, supplier_id, supplier)
        before = (case.reading or EMPTY)._asdict()
        fixed = {
            name: {"before": before[name], "now": value}
            for name, value in values.items()
            if before[name] != value
        }
        facts = {"fixed": fixed, "confirmed": sorted(failed)}
        if unseen:
            facts["unseen"] = list(unseen)
        try:
            signed = self.store.approve(case_id, version, by, reading, checks, final, facts)
        except NumberTaken:
            raise Refused("repeated") from None
        if not signed:
            raise Refused("changed")
        self._fire(case_id)
        return self.show(case_id)

    def reject(self, case_id: int, by: str, version: int, reason: str) -> dict:
        self._known(by)
        self._waiting(case_id, version)
        if not reason.strip():
            raise Refused("needs_a_reason")
        if not self.store.reject(case_id, version, by, reason.strip()):
            raise Refused("changed")
        return self.show(case_id)

    def add_supplier(self, by: str, supplier: Supplier) -> int:
        self._known(by)
        if not compact(supplier.name) or not compact(supplier.tax_id):
            raise Refused("cannot_use", field="supplier")
        if supplier.currency not in CURRENCIES:
            raise Refused("cannot_use", field="currency")
        supplier_id = self.store.add_supplier(by, supplier)
        if supplier_id is None:
            raise Refused("supplier_exists")
        return supplier_id

    def change_account(self, supplier_id: int, by: str, account: str) -> None:
        """Aprobar una factura con otra cuenta no cambia la anotada: esto es una decisión aparte."""
        self._known(by)
        if not compact(account):
            raise Refused("cannot_use", field="account")
        if not self.store.change_account(supplier_id, by, account):
            raise Refused("not_found")

    # --- Mirar ----------------------------------------------------------------------------------

    def checks(self, case: Case, reading: Reading | None = None) -> list[Check]:
        """Los controles de un caso. Mientras espera se hacen de nuevo cada vez, porque lo de afuera
        cambia: se da de alta al proveedor, o se rechaza la primera de dos repetidas."""
        if case.state != "waiting" and reading is None:
            return self.store.checks(case.id, case.version)
        reading = reading or case.reading or EMPTY
        return self._run_checks(case, reading, case.text or "", case.photos)

    def show(self, case_id: int) -> dict:
        case = self._case(case_id)
        checks = self.checks(case)
        return {
            **self._row(case, checks),
            "version": case.version,
            "read_by": case.read_by,
            "reading": case.reading._asdict() if case.reading else None,
            "checks": [explained(check) for check in checks],
            "final": case.final._asdict() if case.final else None,
            "erp_id": case.erp_id,
            "history": [event._asdict() for event in case.history],
        }

    def rows(self, states: Sequence[str]) -> list[dict]:
        return [self._row(case, self.checks(case)) for case in self.store.cases(states)]

    def summary(self, case_id: int) -> str:
        case = self._case(case_id)
        return summary(case, self.checks(case), self.link(case_id))

    def list_as_text(self) -> str:
        """Las que esperan a una persona o a que las lean, y cuántas hay de cada clase."""
        count = self.store.count()
        rows = [", ".join(f"{many} {state}" for state, many in count.items()), ""]
        for case in self.store.cases(["received", "waiting"]):
            stopped = ["not read yet"]
            if case.state == "waiting":
                stopped = reasons(case, self.checks(case)) or ["ready to sign"]
            rows += [f"{title(case)}", f"  {'; '.join(stopped)}", f"  {self.link(case.id)}", ""]
        return "\n".join(rows)

    def link(self, case_id: int) -> str:
        return f"{self.config.link}/invoices/{case_id}"

    def catch_up(self) -> int:
        """Lee las que quedaron anotadas sin leer, porque se cortó algo. Se hace al arrancar."""
        left = [case.id for case in self.store.cases(["received"])]
        for case_id in reversed(left):
            self._read(case_id)
        return len(left)

    # --- Por dentro -----------------------------------------------------------------------------

    def _row(self, case: Case, checks: Sequence[Check]) -> dict:
        waiting = case.state == "waiting"
        return {
            "id": case.id,
            "state": case.state,
            "arrived": case.arrived,
            "sender": case.sender,
            "subject": case.subject,
            "file_name": case.file_name,
            "supplier": case.reading.supplier if case.reading else None,
            "number": case.reading.number if case.reading else None,
            "total": case.reading.total if case.reading else None,
            "problem": case.problem,
            "reasons": reasons(case, checks) if waiting else [],
            "reasons_es": reasons(case, checks, "es") if waiting else [],
        }

    def _case(self, case_id: int) -> Case:
        case = self.store.case(case_id)
        if case is None:
            raise Refused("not_found")
        return case

    def _waiting(self, case_id: int, version: int) -> Case:
        case = self._case(case_id)
        if case.state != "waiting":
            raise Refused("not_waiting", state=case.state)
        if case.version != version:
            raise Refused("changed")
        return case

    def _supplier_to_sign(self, reading: Reading, checks: Sequence[Check]) -> tuple[int, Supplier]:
        """La ficha a la que se le carga. Una repetida, o alguien sin ficha, no se firma aunque la
        persona lo confirme."""
        for check in checks:
            if check.rule == "not_seen" and "case" in check.facts:
                raise Refused("repeated", case=check.facts["case"])
        suppliers = self.store.suppliers()
        supplier = find_supplier(reading, suppliers.values())
        if supplier is None:
            raise Refused("unknown_supplier")
        return next(key for key, one in suppliers.items() if one is supplier), supplier

    def _known(self, by: str) -> None:
        if by not in self.config.reviewers:
            raise Refused("unknown_reviewer")

    def _read(self, case_id: int) -> None:
        with self._one_at_a_time:
            case = self._case(case_id)
            if case.state != "received":
                return
            pages, reading, problem = Pages(""), None, None
            try:
                pages = self._open_pdf(self.store.pdf(case_id))
                reading = self._reader(pages.text)
                if not is_text(reading):
                    reading, problem = None, "reader"
            except PdfProblem as error:
                problem = error.reason
            except Exception:  # se rompa lo que se rompa, la factura va a una persona
                log.exception("No se pudo leer el caso %s", case_id)
                problem = "reader"
            checks = self._run_checks(case, reading or EMPTY, pages.text, pages.photos)
            self.store.add_reading(
                case_id,
                self.reader_name,
                reading,
                checks,
                text=pages.text or None,
                photos=pages.photos,
                problem=problem,
            )
        if self.config.let_alone and not problem and all(check.ok for check in checks):
            self._sign_alone(case_id)

    def _run_checks(
        self, case: Case, reading: Reading, text: str, photos: Sequence[int]
    ) -> list[Check]:
        seen = self.store.seen_before(case, reading)
        suppliers = list(self.store.suppliers().values())
        checks = run_checks(
            text, reading, suppliers, seen, case.sha, case.today, self.config.checks
        )
        if photos:  # esa hoja puede ser otra factura, y nadie la leyó
            unread = Check("one_invoice", False, {"photos": list(photos)})
            checks = [unread if check.rule == "one_invoice" else check for check in checks]
        return checks

    def _sign_alone(self, case_id: int) -> None:
        case = self._case(case_id)
        suppliers = self.store.suppliers()
        supplier = find_supplier(case.reading, suppliers.values())
        supplier_id = next(key for key, one in suppliers.items() if one is supplier)
        checks = self.checks(case)
        if not all(check.ok for check in checks):
            return
        try:
            final = settle(case.reading, supplier_id, supplier)
            signed = self.store.approve(
                case_id, case.version, CHECKS, case.reading, checks, final, {}
            )
        except (Refused, NumberTaken):
            return  # queda esperando a una persona
        if signed:
            self._fire(case_id)


def settle(reading: Reading, supplier_id: int, supplier: Supplier) -> Final:
    """Pasa a valores lo que se va a cargar. Lo que no se entiende no se puede firmar."""

    def use(name: str, understand: Callable, raw: str | None):
        try:
            return understand(raw or "")
        except ValueProblem:
            raise Refused("cannot_use", field=name) from None

    number = same_text(reading.number or "")
    if not NUMBER.fullmatch(number):
        raise Refused("cannot_use", field="number")
    code = use("currency", currency, reading.currency)
    if code is None:  # "$" a secas: lo dice la ficha, si no trabaja en otra moneda
        if supplier.currency in ("USD", "EUR"):
            raise Refused("cannot_use", field="currency")
        code = supplier.currency
    net, total = use("net", amount, reading.net), use("total", amount, reading.total)
    for name, value in (("net", net), ("total", total)):
        if not 0 < value < 10**12:
            raise Refused("cannot_use", field=name)
    return Final(
        supplier_id=supplier_id,
        number=number,
        issued=use("issued", date_of, reading.issued),
        due=use("due", date_of, reading.due) if reading.due else None,
        net=net,
        taxes=tuple(use("taxes", amount, tax) for tax in reading.taxes),
        total=total,
        currency=code,
    )
