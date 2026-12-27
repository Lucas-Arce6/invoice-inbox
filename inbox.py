"""La bandeja desde la terminal: ver qué espera, corregir, firmar o rechazar.

    python inbox.py                       # las que esperan
    python inbox.py show 3
    python inbox.py approve 3 --by Ana
    python inbox.py approve 3 --by Ana --set total=121.000,00 --confirm in_the_text
    python inbox.py reject 3 --by Ana --reason "not ours"
    python inbox.py add-supplier --by Ana --name "Nueva S.A." --tax-id 30-1-2 --currency ARS
    python inbox.py change-account 2 --by Ana --account 0000000100000000001236
    python inbox.py remind                # el recordatorio, sin esperar a mañana

Hace lo mismo que va a hacer la página de la etapa 4, y le pide las cosas a la misma API.
"""

import argparse
from collections.abc import Sequence

import httpx

from invoices.checks import RULES, Reading
from postbox import visible
from serve import settings

API = "http://127.0.0.1:8070"
REMINDER = "http://127.0.0.1:5678/webhook/invoice-reminder"
WHY = {
    "unconfirmed": "Hay controles que no pasaron. Para firmar igual, agregá --confirm con cada uno",
    "repeated": "Ya había llegado: solo se puede rechazar",
    "unknown_supplier": "Ese proveedor no está en la lista: primero hay que darlo de alta",
    "cannot_use": "Ese dato no se entiende: corregilo con --set",
    "changed": "Alguien la cambió mientras tanto: mirala de nuevo",
    "not_waiting": "Ya está decidida",
    "unknown_reviewer": "Esa persona no está en la lista de quienes firman",
    "not_found": "No existe",
    "needs_a_reason": "Falta decir por qué",
    "supplier_exists": "Ya hay un proveedor con ese número fiscal",
}


def corrections(pairs: Sequence[str]) -> dict[str, object]:
    """`total=1.234,56` es una corrección. Los impuestos se pueden repetir, y vacío borra el dato."""
    values: dict[str, object] = {}
    for pair in pairs:
        name, mark, value = pair.partition("=")
        if not mark or name not in Reading._fields:
            raise SystemExit(f"No entiendo {pair!r}. Los datos son: {', '.join(Reading._fields)}")
        if name == "taxes":
            values.setdefault(name, [])
            values[name] += [value] if value else []
        else:
            values[name] = value or None
    return values


def ask(client: httpx.Client, method: str, path: str, **body: object) -> httpx.Response:
    answer = client.request(method, path, json=body or None)
    if answer.is_success:
        return answer
    if "json" not in answer.headers.get("content-type", ""):
        raise SystemExit(f"La API contestó {answer.status_code}. Mirá su registro.")
    problem = answer.json()
    why = problem.pop("detail", answer.status_code)
    if isinstance(why, list):  # un dato con mala forma: la API dice cuál y por qué
        why = "; ".join(f"{'.'.join(map(str, one['loc'][1:]))}: {one['msg']}" for one in why)
    details = "; ".join(f"{name}: {value}" for name, value in problem.items())
    raise SystemExit(visible(f"{WHY.get(why, why)}. {details}".strip()))


def options() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="La bandeja de facturas, en la terminal.")
    actions = parser.add_subparsers(dest="action")
    actions.add_parser("list", help="las que esperan a una persona")
    actions.add_parser("remind", help="manda el recordatorio y vuelve a cargar lo aprobado")
    for name, text in (
        ("show", "una factura entera"),
        ("approve", "firmarla"),
        ("reject", "rechazarla"),
        ("add-supplier", "dar de alta a un proveedor"),
        ("change-account", "cambiar la cuenta anotada de un proveedor"),
    ):
        action = actions.add_parser(name, help=text)
        if name != "add-supplier":
            action.add_argument("id", type=int)
        if name != "show":
            action.add_argument("--by", required=True, help="quién firma")
        if name == "approve":
            action.add_argument("--set", action="append", default=[], metavar="DATO=VALOR")
            action.add_argument("--confirm", action="append", default=[], choices=RULES)
        if name == "reject":
            action.add_argument("--reason", required=True)
        if name == "add-supplier":
            action.add_argument("--name", required=True)
            action.add_argument("--tax-id", required=True)
            action.add_argument("--currency", required=True, choices=("ARS", "USD", "EUR"))
            action.add_argument("--account")
        if name == "change-account":
            action.add_argument("--account", required=True)
    return parser


def main() -> None:
    args = options().parse_args()
    try:
        with httpx.Client(base_url=API, timeout=60) as client:
            print(run(args, client))
    except httpx.TransportError as error:
        raise SystemExit("La API no contesta. ¿Está prendido el circuito?") from error


def run(args: argparse.Namespace, client: httpx.Client) -> str:
    """Hace lo pedido y devuelve qué mostrar."""
    match args.action:
        case None | "list":
            return visible(ask(client, "GET", "/text/invoices").text)
        case "show":
            return visible(ask(client, "GET", f"/text/invoices/{args.id}").text)
        case "remind":
            key = {"X-Api-Key": settings()["HOOK_KEY"]}
            httpx.post(REMINDER, headers=key, timeout=20).raise_for_status()
            return "Pedido. El recordatorio llega en unos segundos."
        case "approve" | "reject":
            path = f"/api/invoices/{args.id}"
            body = {"by": args.by, "version": ask(client, "GET", path).json()["version"]}
            if args.action == "approve":
                body |= {"values": corrections(args.set), "confirmed": args.confirm}
            else:
                body["reason"] = args.reason
            state = ask(client, "POST", f"{path}/{args.action}", **body).json()["state"]
            return f"Factura {args.id}: {state}."
        case "add-supplier":
            card = {"name": args.name, "tax_id": args.tax_id, "currency": args.currency}
            made = ask(client, "POST", "/api/suppliers", by=args.by, account=args.account, **card)
            return f"Proveedor {made.json()['id']} dado de alta."
        case "change-account":
            path = f"/api/suppliers/{args.id}/account"
            ask(client, "POST", path, by=args.by, account=args.account)
            return f"Proveedor {args.id}: cuenta cambiada."
    raise AssertionError(args.action)


if __name__ == "__main__":
    main()
