"""La ventanilla: FastAPI recibe los pedidos, revisa que vengan bien y se los pasa al escritorio.

Hay dos clases de visitas. n8n muestra una clave (`X-Api-Key`). La persona no, porque en esta compu
trabaja ella sola: en su lugar se rechaza lo que venga de otra página o con otro nombre de servidor.

- De n8n: `POST /api/invoices`, `/api/invoices/{id}/noticed` y `/loaded`, `GET /api/invoices/{id}/entry`
  y `POST /api/daily-check`.
- De la persona: `GET /api/desk`, `/api/invoices`, `/api/invoices/{id}` y `/pdf`; `POST
  /api/invoices/{id}/check`, `/approve` y `/reject`; `GET` y `POST /api/suppliers`, y `POST
  /api/suppliers/{id}/account`.
- La página, que se abre desde un aviso: `/`, `/invoices` y `/invoices/{id}`. Si no está armada
  (`npm run build` en `web/`), esas direcciones dan lo mismo en texto.
- De la terminal (`inbox.py`): `GET /text/invoices` y `/text/invoices/{id}`.
"""

import mimetypes
import secrets
from collections.abc import Callable, Sequence
from decimal import Decimal
from pathlib import Path
from typing import Annotated, Literal
from urllib.parse import urlsplit

from fastapi import Depends, FastAPI, Form, Header, HTTPException, Request, Response, UploadFile
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .checks import Reading, Supplier
from .desk import Desk, Refused
from .store import STATES

MAX_BODY = 26_000_000  # un mail no trae más de 25 MB. El tope del PDF, 10 MB, se mira después
HOSTS = ("127.0.0.1", "localhost", "api")  # "api" es el nombre con que la llama n8n
HTTP = {"not_found": 404} | dict.fromkeys(
    ("unknown_reviewer", "cannot_use", "unconfirmed", "needs_a_reason"), 422
)  # lo demás es 409: el caso ya no está como creía quien pidió
RULES = "default-src 'none'; frame-ancestors 'none'"
# La página corre y carga solo lo suyo. `blob:` es la hoja que dibuja ella misma, y `connect`, la API.
PAGE_RULES = "; ".join(
    [
        "default-src 'none'",
        *(f"{kind}-src 'self'" for kind in ("script", "style", "font", "connect", "worker")),
        "img-src 'self' blob:",
        *(f"{what} 'none'" for what in ("base-uri", "form-action", "frame-ancestors")),
    ]
)
# En Windows, otro programa puede haber cambiado de qué clase es un .js, y así el navegador no lo corre.
for ending in (".js", ".mjs"):
    mimetypes.add_type("text/javascript", ending)


def printable(text: str) -> str:
    if not text.isprintable():
        raise ValueError("only printable characters, in one line")
    return text


def _line(most: int):
    limits = StringConstraints(strip_whitespace=True, min_length=1, max_length=most)
    return Annotated[str, limits, AfterValidator(printable)]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Values(Strict):
    """Las correcciones: solo los datos que se cambian, escritos como en el papel."""

    supplier: _line(128) | None = None
    tax_id: _line(40) | None = None
    number: _line(40) | None = None
    issued: _line(40) | None = None
    due: _line(40) | None = None
    net: _line(40) | None = None
    taxes: Annotated[list[_line(40)], Field(max_length=10)] = []
    total: _line(40) | None = None
    currency: _line(40) | None = None
    account: _line(60) | None = None

    def changed(self) -> dict:
        """Solo lo que mandaron, con los impuestos como los guarda una lectura."""
        values = self.model_dump(exclude_unset=True)
        if "taxes" in values:
            values["taxes"] = tuple(values["taxes"])
        return values


class Trial(Strict):
    version: int
    values: Values = Values()


class Approval(Trial):
    by: _line(60)
    confirmed: Annotated[list[_line(40)], Field(max_length=9)] = []
    read: Annotated[
        dict[_line(40), Annotated[str, Field(max_length=300)]], Field(max_length=9)
    ] = {}
    unseen: Annotated[list[Literal[*Reading._fields, "paper"]], Field(max_length=11)] = []


class Rejection(Strict):
    by: _line(60)
    version: int
    reason: _line(500)


class NewSupplier(Strict):
    by: _line(60)
    name: _line(128)
    tax_id: _line(40)
    currency: Literal["ARS", "USD", "EUR"]
    account: _line(60) | None = None
    direct_debit: bool = False


class NewAccount(Strict):
    by: _line(60)
    account: _line(60)


class Saved(BaseModel):
    """Lo que quedó en Dolibarr, como lo cuenta su API."""

    id: int
    ref_supplier: str | None = None
    multicurrency_code: str | None = None
    date: int | str | None = None
    date_echeance: int | str | None = None
    total_ttc: Decimal | str | None = None
    multicurrency_total_ttc: Decimal | str | None = None


def create_app(
    desk: Desk,
    api_key: str,
    ready: Callable[[], bool] = lambda: True,
    hosts: Sequence[str] = HOSTS,
    page: Path | None = None,
) -> FastAPI:
    if len(api_key) < 20:
        raise ValueError("la clave de la API es muy corta: hay que generarla con make_keys.py")
    app = FastAPI(
        title="invoice-inbox",
        summary="Supplier invoices: read by an AI, checked by code, signed by a person.",
        docs_url=None,  # su página carga un programa de afuera, al lado de las facturas
        redoc_url=None,
        max_body_size=MAX_BODY,
    )

    @app.middleware("http")
    async def guard(request: Request, call_next):
        origin = request.headers.get("origin")
        if origin and urlsplit(origin).hostname not in hosts:
            return JSONResponse({"detail": "other_site"}, 403)
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        outside = request.url.path.startswith("/api/")  # el PDF lo escribió un desconocido
        response.headers["Content-Security-Policy"] = RULES if outside else PAGE_RULES
        response.headers["Cache-Control"] = "no-store"
        return response

    app.add_middleware(TrustedHostMiddleware, allowed_hosts=list(hosts))

    @app.exception_handler(Refused)
    def refuse(request: Request, error: Refused) -> JSONResponse:
        return JSONResponse({"detail": error.reason, **error.facts}, HTTP.get(error.reason, 409))

    def machine(x_api_key: Annotated[str, Header()] = "") -> None:
        if not secrets.compare_digest(x_api_key.encode(), api_key.encode()):
            raise HTTPException(401, "wrong_key")

    from_n8n = [Depends(machine)]

    # --- n8n --------------------------------------------------------------------------------

    @app.post("/api/invoices", dependencies=from_n8n)
    def take_in(
        file: UploadFile,
        mail_id: Annotated[str, Form(min_length=1)],
        sender: Annotated[str, Form()] = "",
        subject: Annotated[str, Form()] = "",
    ) -> dict:
        """Un PDF que llegó por mail. Se puede repetir: el mismo mail con el mismo archivo es un caso."""
        name = file.filename or "invoice.pdf"
        return desk.take_in(file.file.read(), name, mail_id, sender, subject)

    @app.post("/api/invoices/{case_id}/noticed", dependencies=from_n8n)
    def noticed(case_id: int) -> dict:
        desk.noticed(case_id)
        return {"id": case_id}

    @app.get("/api/invoices/{case_id}/entry", dependencies=from_n8n)
    def entry(case_id: int) -> dict:
        return desk.entry(case_id)

    @app.post("/api/invoices/{case_id}/loaded", dependencies=from_n8n)
    def loaded(case_id: int, saved: Saved) -> dict:
        case = desk.loaded(case_id, saved.model_dump())
        return {"id": case["id"], "state": case["state"]}

    @app.post("/api/daily-check", dependencies=from_n8n)
    def daily_check() -> dict:
        """Una vez por día: toma lo que se perdió en el camino y dice qué quedó pendiente."""
        return desk.daily_check()

    # --- La persona -------------------------------------------------------------------------

    @app.get("/api/desk")
    def about() -> dict:
        """Quiénes firman y quién lee."""
        return {"reviewers": desk.config.reviewers, "reader": desk.reader_name}

    @app.get("/api/invoices")
    def invoices(state: Literal[STATES] | None = None) -> list[dict]:
        return desk.rows([state] if state else STATES)

    @app.get("/api/invoices/{case_id}")
    def invoice(case_id: int) -> dict:
        return desk.show(case_id)

    @app.get("/api/invoices/{case_id}/pdf")
    def pdf(case_id: int) -> Response:
        data = desk.store.pdf(case_id)
        if data is None:
            raise HTTPException(404, "not_found")
        name = f'inline; filename="case-{case_id}.pdf"'
        return Response(data, media_type="application/pdf", headers={"Content-Disposition": name})

    @app.post("/api/invoices/{case_id}/check")
    def check(case_id: int, body: Trial) -> dict:
        """Cómo quedaría con esas correcciones. No guarda ni firma nada."""
        return desk.try_out(case_id, body.version, body.values.changed())

    @app.post("/api/invoices/{case_id}/approve")
    def approve(case_id: int, body: Approval) -> dict:
        fixed = body.values.changed()
        ticked = (body.confirmed, body.read, body.unseen)
        return desk.approve(case_id, body.by, body.version, fixed, *ticked)

    @app.post("/api/invoices/{case_id}/reject")
    def reject(case_id: int, body: Rejection) -> dict:
        return desk.reject(case_id, body.by, body.version, body.reason)

    @app.get("/api/suppliers")
    def suppliers() -> list[dict]:
        return [{"id": key, **one._asdict()} for key, one in desk.store.suppliers().items()]

    @app.post("/api/suppliers", status_code=201)
    def add_supplier(body: NewSupplier) -> dict:
        card = body.model_dump(exclude={"by"})
        return {"id": desk.add_supplier(body.by, Supplier(**card))}

    @app.post("/api/suppliers/{supplier_id}/account")
    def change_account(supplier_id: int, body: NewAccount) -> dict:
        desk.change_account(supplier_id, body.by, body.account)
        return {"id": supplier_id}

    @app.get("/healthz")
    def healthz() -> dict:
        return {"ok": True, "reader": desk.reader_name, "ready": ready()}

    built = page if page and (page / "index.html").is_file() else None
    _serve_text(app, desk, ["/text/invoices"] if built else ["/text/invoices", "/invoices", "/"])
    if built:
        _serve_page(app, built)
    return app


def _serve_page(app: FastAPI, page: Path) -> None:
    @app.get("/", include_in_schema=False)
    @app.get("/invoices", include_in_schema=False)
    @app.get("/invoices/{case_id}", include_in_schema=False)
    def the_page() -> FileResponse:
        """Siempre la misma: qué factura mostrar lo mira ella en la dirección."""
        return FileResponse(page / "index.html")

    app.mount("/", StaticFiles(directory=page), name="page")


def _serve_text(app: FastAPI, desk: Desk, paths: Sequence[str]) -> None:
    def list_as_text() -> str:
        return desk.list_as_text()

    def as_text(case_id: int) -> str:
        return desk.summary(case_id)

    for path in paths:
        app.get(path, response_class=PlainTextResponse)(list_as_text)
        if path != "/":
            app.get(f"{path}/{{case_id}}", response_class=PlainTextResponse)(as_text)
