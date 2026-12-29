"""Los textos que lee la persona: por qué frenó cada control, los avisos y el resumen.

Los avisos y el resumen van en inglés. Los motivos, en los dos idiomas de la página.

Casi todo lo que hay en un caso lo escribió un desconocido: el asunto del mail, el nombre del archivo y
los datos del papel. Por eso todo pasa por `clean` antes de ir a un mail o a una terminal.
"""

from collections.abc import Sequence
from decimal import Decimal
from typing import Literal, NamedTuple

from .checks import Check, Reading
from .store import Case

Lang = Literal["en", "es"]
LANGS: tuple[Lang, ...] = ("en", "es")


class Said(NamedTuple):
    """Lo mismo en los dos idiomas, uno al lado del otro: así se nota si falta o si dicen cosas distintas."""

    en: str
    es: str


FIELDS = {
    "supplier": "Supplier",
    "tax_id": "Tax ID",
    "number": "Number",
    "issued": "Issued",
    "due": "Due",
    "net": "Net",
    "taxes": "Taxes",
    "total": "Total",
    "currency": "Currency",
    "account": "Bank account",
}
# Cómo se nombra cada dato en medio de un motivo.
NAMES = {
    "supplier": Said("supplier", "proveedor"),
    "tax_id": Said("tax id", "CUIT"),
    "number": Said("number", "número"),
    "issued": Said("issued", "emisión"),
    "due": Said("due", "vencimiento"),
    "net": Said("net", "neto"),
    "taxes": Said("taxes", "impuestos"),
    "total": Said("total", "total"),
    "currency": Said("currency", "moneda"),
    "account": Said("bank account", "cuenta bancaria"),
}
PROBLEMS = {
    "too_big": Said("the PDF is over 10 MB", "el PDF pesa más de 10 MB"),
    "too_long": Said(
        "the PDF is too long to be one invoice", "el PDF es demasiado largo para ser una factura"
    ),
    "too_slow": Said("the PDF took too long to open", "el PDF tardó demasiado en abrirse"),
    "locked": Said("the PDF has a password", "el PDF tiene contraseña"),
    "broken": Said("the PDF is damaged", "el PDF está dañado"),
    "no_text": Said(
        "the PDF is a photo or a scan: there is no text to read",
        "el PDF es una foto o un escaneo: no hay texto para leer",
    ),
    "reader": Said(
        "the reader failed, so the form is empty", "el lector falló, así que la ficha está vacía"
    ),
}
# Por qué frenó un control (ver `motive`). Lo que va entre llaves son datos del caso.
WHY = {
    "photos": Said(
        "page {pages} is only a picture, and nobody has read it",
        "la página {pages} es solo una imagen, y nadie la leyó",
    ),
    "other_paper": Said(
        "it looks like another kind of document: {paper}",
        "parece otra clase de documento: {paper}",
    ),
    "many_numbers": Said(
        "it names more than one invoice: {numbers}", "nombra más de una factura: {numbers}"
    ),
    "no_number": Said(
        "no invoice number was found on the paper",
        "no se encontró ningún número de factura en el papel",
    ),
    "missing": Said("missing: {missing}", "falta: {missing}"),
    "not_there": Said(
        "not on the paper as written here: {missing}",
        "no está en el papel como figura acá: {missing}",
    ),
    "nothing": Said(
        "there is nothing to compare with the paper", "no hay nada para comparar con el papel"
    ),
    "wrong_sum": Said(
        "net plus tax is {sum} and the total says {total}",
        "el neto más los impuestos da {sum} y el total dice {total}",
    ),
    "no_taxes": Said(
        "it has no taxes, so the sum proves nothing",
        "no tiene impuestos, así que la suma no prueba nada",
    ),
    "no_amount": Said(
        "an amount cannot be read, so the sum cannot be done",
        "hay un importe que no se puede leer, así que la suma no se puede hacer",
    ),
    "not_a_date": Said("a date cannot be read", "hay una fecha que no se puede leer"),
    "two_ways": Said(
        "a date can be read two ways: day first or month first",
        "hay una fecha que se lee de dos formas: con el día o con el mes primero",
    ),
    "future": Said("it was issued in the future", "la fecha de emisión es futura"),
    "too_old": Said("it is more than a year old", "tiene más de un año"),
    "due_before_issued": Said(
        "it is due before it was issued", "vence antes de la fecha de emisión"
    ),
    "unknown": Said("this supplier is not on the list", "este proveedor no está en la lista"),
    "mismatch": Said(
        "the name and the tax ID belong to different suppliers",
        "el nombre y el CUIT son de proveedores distintos",
    ),
    "currency": Said(
        "this is not the currency this supplier uses", "esta no es la moneda que usa este proveedor"
    ),
    "repeated": Said("it arrived before, as case {case}", "ya había llegado: es el caso {case}"),
    "cannot_tell": Said(
        "without a tax ID and a number, nobody can tell if it arrived before",
        "sin CUIT y número, nadie puede saber si ya había llegado",
    ),
    "no_account": Said(
        "there is no bank account on file, and the paper says {strange}",
        "no hay ninguna cuenta bancaria anotada, y el papel dice {strange}",
    ),
    "other_account": Said(
        "this is not the bank account on file ({on_file}): {strange}",
        "esta no es la cuenta bancaria anotada ({on_file}): {strange}",
    ),
    "unread_account": Said(
        "the paper names a bank account that cannot be read",
        "el papel nombra una cuenta bancaria que no se puede leer",
    ),
    "no_supplier": Said(
        "without a known supplier, the bank account cannot be compared",
        "sin un proveedor conocido, la cuenta bancaria no se puede comparar",
    ),
    "limit": Said("it is over {sign_above}", "pasa de {sign_above}"),
}


def clean(raw: object, most: int = 200) -> str:
    """Un solo renglón, sin letras invisibles ni órdenes para la terminal."""
    text = "".join(letter if letter.isprintable() else " " for letter in str(raw))
    text = " ".join(text.split())
    return text if len(text) <= most else text[: most - 1] + "…"


def motive(check: Check) -> tuple[str, dict]:
    """Qué le llamó la atención a ese control: cuál de los motivos de `WHY` es, y sus datos."""
    facts = check.facts
    match check.rule:
        case "one_invoice" if facts.get("photos"):
            return "photos", {"pages": ", ".join(map(str, facts["photos"]))}
        case "one_invoice" if facts.get("paper"):
            return "other_paper", facts
        case "one_invoice" if len(facts.get("numbers", ())) > 1:
            return "many_numbers", {"numbers": ", ".join(facts["numbers"])}
        case "one_invoice":
            return "no_number", {}
        case "complete":
            return "missing", facts
        case "in_the_text":
            return "not_there" if facts["missing"] else "nothing", facts
        case "adds_up" if facts.get("sum") and facts["sum"] != facts["total"]:
            return "wrong_sum", facts
        case "adds_up":
            return "no_taxes" if facts else "no_amount", {}
        case "dates" | "supplier":
            return facts["why"], {}
        case "not_seen":
            return "repeated" if facts.get("case") else "cannot_tell", facts
        case "account" if facts.get("strange"):
            # Con la anotada al lado: si la cambian, el motivo es otro, y lo que ya se marcó no vale.
            known = facts | {"strange": ", ".join(facts["strange"])}
            return "other_account" if facts.get("on_file") else "no_account", known
        case "account":
            return "unread_account" if facts.get("why") else "no_supplier", {}
        case "limit":
            return "limit", facts
    raise ValueError(f"un control sin motivos escritos: {check.rule}")


def _amount(raw: str) -> str:
    """Un importe con el punto y la coma como se usan en castellano: 754941.58 es 754.941,58."""
    return f"{Decimal(raw):,}".translate(str.maketrans(",.", ".,"))


def why(check: Check, lang: Lang = "en") -> str:
    """Ese motivo en palabras."""
    key, facts = motive(check)
    if "missing" in facts:
        names = [getattr(NAMES[field], lang) for field in facts["missing"]]
        facts = facts | {"missing": ", ".join(names)}
    if lang == "es":
        amounts = {"sum", "total", "sign_above"} & facts.keys()
        facts = facts | {name: _amount(facts[name]) for name in amounts}
    return getattr(WHY[key], lang).format_map(facts)


def where(check: Check) -> list[str]:
    """Qué datos hay que mirar por ese control, para marcarlos en la página y en el papel."""
    match check.rule:
        case "one_invoice" if check.facts.get("numbers"):
            return ["number"]
        case "complete" | "in_the_text":
            return list(check.facts["missing"])
        case "adds_up":
            return ["net", "taxes", "total"]
        case "dates":
            why_not = check.facts["why"]
            if why_not == "two_ways":
                return check.facts["dates"]
            both = ["issued", "due"]
            return {"due_before_issued": both, "not_a_date": both}.get(why_not, ["issued"])
        case "supplier" if check.facts["why"] == "currency":
            return ["currency"]
        case "supplier":
            return ["supplier", "tax_id"]
        case "not_seen":
            return ["tax_id", "number"]
        case "account":
            return ["account"]
        case "limit":
            return ["total"]
    return []


def explained(check: Check) -> dict:
    """Un control para la página: si no pasó, con el motivo escrito y los datos que hay que mirar.

    El motivo en inglés es, además, el que se compara al firmar, se lea en el idioma que se lea."""
    failed = not check.ok
    return {
        **check._asdict(),
        "why": clean(why(check)) if failed else None,
        "why_es": clean(why(check, "es")) if failed else None,
        "fields": where(check) if failed else [],
    }


def reasons(case: Case, checks: Sequence[Check], lang: Lang = "en") -> list[str]:
    """Por qué no pasa sola, en el orden de los controles."""
    if case.problem:
        return [getattr(PROBLEMS[case.problem], lang)]
    return [clean(why(check, lang)) for check in checks if not check.ok]


def title(case: Case) -> str:
    """Cómo se la nombra: el proveedor y el número o, si no se leyeron, el archivo."""
    reading = case.reading
    if reading and reading.supplier and reading.number:
        return clean(f"{reading.supplier} {reading.number}", 90)
    return clean(case.file_name, 90)


def form(reading: Reading | None) -> list[str]:
    """Los diez datos, uno por renglón."""
    said = reading._asdict() if reading else {}
    rows = []
    for name, label in FIELDS.items():
        value = said.get(name)
        value = " + ".join(value) if isinstance(value, tuple) else value
        rows.append(f"  {label:<13} {clean(value) if value else '-'}")
    return rows


def notice(case: Case, checks: Sequence[Check], link: str) -> dict[str, str]:
    """El aviso de que una factura espera a una persona."""
    stopped = reasons(case, checks)
    head = "Invoice to review" if stopped else "Invoice to sign"
    body = ["Why it stopped:", *(f"  - {reason}" for reason in stopped)]
    if not stopped:
        body = ["All nine checks passed. It still needs a person's signature."]
    came = f'Sent by {clean(case.sender)}, in the email "{clean(case.subject)}".'
    text = [title(case), "", *body, "", *form(case.reading), "", came, link, ""]
    return {"subject": f"{head}: {title(case)}", "text": "\n".join(text)}


def reminder(
    waiting: int, unloaded: int, link: str, missed: int = 0, unopened: int = 0, looked: bool = True
) -> dict[str, str] | None:
    """El recordatorio de cada día. Si no hay nada pendiente, no se manda."""
    if not (waiting or unloaded or missed or unopened) and looked:
        return None
    lines = []
    if missed:
        lines.append(f"Found in the mailbox, never taken in until now: {missed}")
    if unopened:
        lines.append(f"Emails that could not be opened, please look at them: {unopened}")
    if not looked:
        lines.append("The mailbox did not answer, so nobody checked if an email was missed.")
    if waiting:
        lines.append(f"Waiting for a person: {waiting}")
    if unloaded:
        lines.append(f"Approved, but not in Dolibarr yet: {unloaded}. Trying again now.")
    subject = f"Invoices: {waiting} to review, {unloaded} to load"
    return {"subject": subject, "text": "\n".join([*lines, "", link, ""])}


def summary(case: Case, checks: Sequence[Check], link: str) -> str:
    """El caso entero en texto. Hasta que esté la página, es lo que se abre desde el aviso."""
    rows = [f"Case {case.id}: {title(case)}", f"State: {case.state}", ""]
    rows += form(case.reading)
    if case.state == "waiting":
        stopped = reasons(case, checks)
        rows += ["", "Checks:", *(f"  - {reason}" for reason in stopped or ["all nine passed"])]
    rows += [
        "",
        f"File: {clean(case.file_name)}",
        f"PDF: {link}/pdf".replace("/invoices/", "/api/invoices/"),
    ]
    rows += [f"From: {clean(case.sender)}", "", "History:"]
    for event in case.history:
        facts = "; ".join(f"{name}: {clean(fact)}" for name, fact in event.facts.items() if fact)
        rows.append(
            f"  {event.at:%Y-%m-%d %H:%M} UTC  {clean(event.who)}: {event.what}  {facts}".rstrip()
        )
    return "\n".join(rows) + "\n"
