"""Los textos que lee la persona, en inglés: por qué frenó cada control, los avisos y el resumen.

Casi todo lo que hay en un caso lo escribió un desconocido: el asunto del mail, el nombre del archivo y
los datos del papel. Por eso todo pasa por `clean` antes de ir a un mail o a una terminal.
"""

from collections.abc import Sequence

from .checks import Check, Reading
from .store import Case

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
PROBLEMS = {
    "too_big": "the PDF is over 10 MB",
    "too_long": "the PDF is too long to be one invoice",
    "too_slow": "the PDF took too long to open",
    "locked": "the PDF has a password",
    "broken": "the PDF is damaged",
    "no_text": "the PDF is a photo or a scan: there is no text to read",
    "reader": "the reader failed, so the form is empty",
}
DATES = {
    "not_a_date": "a date cannot be read",
    "future": "it was issued in the future",
    "too_old": "it is more than a year old",
    "due_before_issued": "it is due before it was issued",
}
SUPPLIERS = {
    "unknown": "this supplier is not on the list",
    "mismatch": "the name and the tax ID belong to different suppliers",
    "currency": "this is not the currency this supplier uses",
}


def clean(raw: object, most: int = 200) -> str:
    """Un solo renglón, sin letras invisibles ni órdenes para la terminal."""
    text = "".join(letter if letter.isprintable() else " " for letter in str(raw))
    text = " ".join(text.split())
    return text if len(text) <= most else text[: most - 1] + "…"


def named(fields: Sequence[str]) -> str:
    return ", ".join(FIELDS.get(name, name).lower() for name in fields)


def why(check: Check) -> str:
    """Qué le llamó la atención a ese control."""
    facts = check.facts
    match check.rule:
        case "one_invoice" if facts.get("photos"):
            pages = ", ".join(map(str, facts["photos"]))
            return f"page {pages} is only a picture, and nobody has read it"
        case "one_invoice" if facts.get("paper"):
            return f"it looks like another kind of document: {facts['paper']}"
        case "one_invoice" if len(facts.get("numbers", ())) > 1:
            return f"it names more than one invoice: {', '.join(facts['numbers'])}"
        case "one_invoice":
            return "no invoice number was found on the paper"
        case "complete":
            return f"missing: {named(facts['missing'])}"
        case "in_the_text" if facts["missing"]:
            return f"not on the paper as written here: {named(facts['missing'])}"
        case "in_the_text":
            return "there is nothing to compare with the paper"
        case "adds_up" if facts.get("sum") and facts["sum"] != facts["total"]:
            return f"net plus tax is {facts['sum']} and the total says {facts['total']}"
        case "adds_up" if facts:
            return "it has no taxes, so the sum proves nothing"
        case "adds_up":
            return "an amount cannot be read, so the sum cannot be done"
        case "dates":
            return DATES[facts["why"]]
        case "supplier":
            return SUPPLIERS[facts["why"]]
        case "not_seen" if facts.get("case"):
            return f"it arrived before, as case {facts['case']}"
        case "not_seen":
            return "without a tax ID and a number, nobody can tell if it arrived before"
        case "account" if facts.get("strange"):
            # Con la anotada al lado: si la cambian, el motivo es otro, y lo que ya se marcó no vale.
            on_file, strange = facts.get("on_file"), ", ".join(facts["strange"])
            if not on_file:
                return f"there is no bank account on file, and the paper says {strange}"
            return f"this is not the bank account on file ({on_file}): {strange}"
        case "account" if facts.get("why"):
            return "the paper names a bank account that cannot be read"
        case "account":
            return "without a known supplier, the bank account cannot be compared"
        case "limit":
            return f"it is over {facts['sign_above']}"
    return check.rule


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
    """Un control para la página: si no pasó, con el motivo escrito y los datos que hay que mirar."""
    failed = not check.ok
    return {
        **check._asdict(),
        "why": clean(why(check)) if failed else None,
        "fields": where(check) if failed else [],
    }


def reasons(case: Case, checks: Sequence[Check]) -> list[str]:
    """Por qué no pasa sola, en el orden de los controles."""
    if case.problem:
        return [PROBLEMS[case.problem]]
    return [clean(why(check)) for check in checks if not check.ok]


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
