"""El escritorio: qué se anota, qué se frena, quién firma y qué pasa cuando algo se repite o se corta."""

import re
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from decimal import Decimal

import pytest
from sqlalchemy import text as sql
from sqlalchemy.exc import DBAPIError
from test_p07_checks import GOOD, OTHER, SUPPLIER, TEXT, TODAY
from test_p07_erp import SAVED
from test_p07_review import draw

from invoices.apart import Pages
from invoices.checks import Check, Supplier
from invoices.desk import CHECKS, Desk, DeskConfig, Refused, settle
from invoices.pdf import read_pdf
from invoices.store import NumberTaken
from invoices.words import LANGS, WHY, explained, motive, where, why

PDF = draw(TEXT)
WRONG_SUM = draw(TEXT.replace("Total $ 121.000,00", "Total $ 112.000,00"))
CONFIG = DeskConfig(today=TODAY)


def with_number(number: str) -> bytes:
    return draw(TEXT.replace("0003-00001207", number))


def read_well(text: str):
    """Un lector de mentira que copia bien el número y el total que estén en el papel."""
    number = text.split("N° ")[1].split()[0]
    total = text.split("Total $ ")[1].split()[0]
    return GOOD._replace(number=number, total=total)


@pytest.fixture
def desk(store):
    """El escritorio con dos proveedores en la lista. Lo que se manda a cargar queda en `sent`."""
    for supplier in (SUPPLIER, OTHER):
        store.add_supplier("setup", supplier)
    sent = []
    # Abre el PDF acá mismo, y no en otro proceso, para que los tests no tarden.
    made = Desk(store, read_well, "ai", sent.append, CONFIG, lambda data: Pages(read_pdf(data)))
    made.sent = sent
    return made


def arrive(desk, data=PDF, mail_id="<1@supplier.test>") -> dict:
    return desk.take_in(data, "invoice.pdf", mail_id, "billing@supplier.test", "Your invoice")


def refused(action, *args, **options) -> Refused:
    with pytest.raises(Refused) as error:
        action(*args, **options)
    return error.value


# --- Recibir ----------------------------------------------------------------------------------


def test_a_good_invoice_waits_for_a_signature(desk):
    """Pasó los nueve controles, pero nadie la da por buena hasta que firme una persona."""
    answer = arrive(desk)
    case = desk.show(answer["id"])
    assert case["state"] == "waiting" and case["reasons"] == [] and answer["notify"]
    assert "sign" in answer["notice"]["subject"] and case["reading"]["total"] == "121.000,00"
    assert [check["ok"] for check in case["checks"]] == [True] * 9 and desk.sent == []


def test_what_stopped_it_is_said_in_plain_words(desk):
    answer = arrive(desk, WRONG_SUM)
    assert desk.show(answer["id"])["reasons"] == [
        "net plus tax is 121000.00 and the total says 112000.00"
    ]
    assert "121000.00" in answer["notice"]["text"]
    assert f"/invoices/{answer['id']}" in answer["notice"]["text"]


def test_same_mail_twice_is_one_case(desk):
    first = arrive(desk)
    desk.noticed(first["id"])
    again = arrive(desk)
    assert again["id"] == first["id"] and not again["notify"]
    assert len(desk.rows(["waiting"])) == 1


def test_a_notice_that_never_left_is_asked_again(desk):
    """Si n8n se cortó antes de mandar el aviso, al reintentar todavía le toca."""
    arrive(desk)
    assert arrive(desk)["notify"]


def test_two_files_in_one_mail_are_two_cases(desk):
    assert arrive(desk)["id"] != arrive(desk, with_number("0003-00001208"))["id"]


def test_same_file_in_another_mail_is_a_repeat(desk):
    first, second = arrive(desk), arrive(desk, mail_id="<2@supplier.test>")
    assert second["id"] != first["id"]
    assert desk.show(second["id"])["reasons"] == [f"it arrived before, as case {first['id']}"]


def test_only_the_later_one_is_a_repeat(desk):
    """Si se frenaran entre sí, no se podría aprobar ninguna."""
    first, second = arrive(desk), arrive(desk, mail_id="<2@supplier.test>")
    assert desk.show(first["id"])["reasons"] == []
    assert refused(desk.approve, second["id"], "Ana", 1, {}, ["not_seen"]).reason == "repeated"
    assert desk.approve(first["id"], "Ana", 1)["state"] == "approved"


def test_after_rejecting_the_first_the_second_is_not_a_repeat(desk):
    first, second = arrive(desk), arrive(desk, mail_id="<2@supplier.test>")
    desk.reject(first["id"], "Ana", 1, "sent by mistake")
    assert desk.show(second["id"])["reasons"] == []
    assert desk.approve(second["id"], "Ana", 1)["state"] == "approved"


def test_a_page_that_is_only_a_photo_stops_it(desk):
    """Puede ser otra factura pegada atrás, y nadie la leyó."""
    desk._open_pdf = lambda data: Pages(read_pdf(data), (2,))
    assert desk.show(arrive(desk)["id"])["reasons"] == [
        "page 2 is only a picture, and nobody has read it"
    ]


def test_a_pdf_that_cannot_be_read_still_opens_a_case(desk):
    answer = arrive(desk, b"nada")
    case = desk.show(answer["id"])
    assert case["state"] == "waiting" and case["reasons"] == ["the PDF is damaged"]
    assert case["reading"] is None and answer["notify"]


@pytest.mark.parametrize("answer", [RuntimeError("se rompió"), "no es una lectura", None])
def test_a_broken_reader_still_opens_a_case(desk, answer):
    def reader(text):
        if isinstance(answer, Exception):
            raise answer
        return answer

    desk._reader = reader
    case = desk.show(arrive(desk)["id"])
    assert case["state"] == "waiting" and case["problem"] == "reader"


def test_equal_requests_at_once_leave_one_case(desk):
    with ThreadPoolExecutor(6) as pool:
        answers = list(pool.map(lambda _: arrive(desk), range(6)))
    assert len({answer["id"] for answer in answers}) == 1
    assert [event["what"] for event in desk.show(answers[0]["id"])["history"]] == [
        "received",
        "read",
    ]


def test_an_unread_case_is_read_later(desk):
    """Se cortó la luz mientras leía: el caso ya estaba anotado, y al volver se lee."""

    class Cut(BaseException):
        pass

    def cut(text):
        raise Cut

    desk._reader = cut
    with pytest.raises(Cut):
        arrive(desk)
    assert [row["state"] for row in desk.rows(["received"])] == ["received"]
    assert desk.daily_check()["waiting"] == 1  # el recordatorio la cuenta igual

    desk._reader = read_well
    assert desk.catch_up() == 1 and desk.catch_up() == 0
    assert desk.rows(["waiting"])[0]["number"] == "0003-00001207"
    assert arrive(desk)["notify"]


def test_it_can_be_told_to_let_good_ones_through(desk):
    desk.config = replace(CONFIG, let_alone=True)
    good, bad = arrive(desk), arrive(desk, WRONG_SUM, "<2@supplier.test>")
    assert good["state"] == "approved" and not good["notify"] and desk.sent == [good["id"]]
    assert desk.show(good["id"])["history"][-1]["who"] == CHECKS
    assert bad["state"] == "waiting"


# --- Decidir ----------------------------------------------------------------------------------


def test_signing_sends_it_to_be_loaded(desk):
    case_id = arrive(desk)["id"]
    case = desk.approve(case_id, "Ana", 1)
    assert case["state"] == "approved" and desk.sent == [case_id]
    assert case["final"]["total"] == Decimal("121000.00") and case["final"]["currency"] == "ARS"
    assert case["final"]["taxes"] == (Decimal("21000.00"),)
    assert case["history"][-1]["who"] == "Ana" and case["history"][-1]["what"] == "approved"


def test_second_decision_is_refused(desk):
    case_id = arrive(desk)["id"]
    desk.approve(case_id, "Ana", 1)
    assert refused(desk.approve, case_id, "Bruno", 1).reason == "not_waiting"
    assert refused(desk.reject, case_id, "Bruno", 1, "no").reason == "not_waiting"
    assert desk.sent == [case_id]


def test_two_people_at_once_and_one_wins(desk):
    case_id = arrive(desk)["id"]

    def sign(who):
        try:
            return desk.approve(case_id, who, 1)["state"]
        except Refused as error:
            return error.reason

    with ThreadPoolExecutor(2) as pool:
        results = sorted(pool.map(sign, ["Ana", "Bruno"]))
    assert results[0] == "approved" and results[1] in ("changed", "not_waiting")
    assert desk.sent == [case_id]


def test_the_database_takes_one_signature_per_version(desk, store):
    """El freno de fondo, sin el control que hace antes el escritorio."""
    case = store.case(arrive(desk)["id"])
    final = settle(case.reading, 1, SUPPLIER)
    assert store.approve(case.id, 1, "Ana", case.reading, [], final, {}) is True
    assert store.approve(case.id, 1, "Bruno", case.reading, [], final, {}) is False
    assert store.reject(case.id, 1, "Bruno", "no") is False


def test_a_failed_check_has_to_be_confirmed_by_name(desk):
    case_id = arrive(desk, WRONG_SUM)["id"]
    error = refused(desk.approve, case_id, "Ana", 1)
    assert error.reason == "unconfirmed" and error.facts == {"rules": ["adds_up"]}
    assert refused(desk.approve, case_id, "Ana", 1, {}, ["dates"]).reason == "unconfirmed"
    case = desk.approve(case_id, "Ana", 1, {}, ["adds_up"])
    assert case["history"][-1]["facts"]["confirmed"] == ["adds_up"]


def test_confirming_a_reason_does_not_confirm_another_one(desk):
    """Marcó el control por un motivo, y mientras tanto el motivo pasó a ser otro."""
    case_id = arrive(desk, WRONG_SUM)["id"]
    trial = desk.try_out(case_id, 1, {})
    read = {check["rule"]: check["why"] for check in trial["checks"] if not check["ok"]}
    old = read | {"adds_up": "the total was another one"}
    error = refused(desk.approve, case_id, "Ana", 1, {}, ["adds_up"], old)
    assert error.reason == "unconfirmed" and error.facts == {"rules": ["adds_up"]}
    assert desk.approve(case_id, "Ana", 1, {}, ["adds_up"], read)["state"] == "approved"


def test_changing_the_account_on_file_undoes_what_was_ticked(desk):
    """Dio por buena una cuenta distinta de la anotada, y mientras tanto la anotada pasó a ser otra."""
    desk.change_account(1, "Ana", "0000099900000000000001")
    case_id = arrive(desk)["id"]

    def reasons_now():
        checks = desk.try_out(case_id, 1, {})["checks"]
        return {check["rule"]: check["why"] for check in checks if not check["ok"]}

    before = reasons_now()
    assert "0000099900000000000001" in before["account"] and SUPPLIER.account in before["account"]
    desk.change_account(1, "Bruno", "0000099900000000000002")
    assert refused(desk.approve, case_id, "Ana", 1, {}, ["account"], before).reason == "unconfirmed"
    signed = desk.approve(case_id, "Ana", 1, {}, ["account"], reasons_now())
    assert signed["state"] == "approved"


def test_what_the_page_could_not_see_stays_in_the_history(desk):
    case = desk.approve(arrive(desk)["id"], "Ana", 1, unseen=["due"])
    assert case["history"][-1]["facts"]["unseen"] == ["due"]


def test_a_correction_goes_through_the_checks_again(desk):
    """Corrigió el total, pero ese importe no está en el papel: eso también lo tiene que asumir."""
    case_id = arrive(desk, WRONG_SUM)["id"]
    fix = {"total": "121.000,00"}
    error = refused(desk.approve, case_id, "Ana", 1, fix)
    assert error.reason == "unconfirmed" and "total" in str(desk.show(case_id)["reading"])
    # 121.000,00 no está escrito en ningún lado en ese papel
    assert error.facts == {"rules": ["in_the_text"]}
    case = desk.approve(case_id, "Ana", 1, fix, ["in_the_text"])
    assert case["final"]["total"] == Decimal("121000.00") and case["read_by"] == "Ana"
    assert case["history"][-1]["facts"]["fixed"] == {
        "total": {"before": "112.000,00", "now": "121.000,00"}
    }


def test_what_the_reader_said_is_kept(desk, store):
    """Aunque lo corrijan, queda lo que había leído la IA: con eso se la puede medir después."""
    case_id = arrive(desk, WRONG_SUM)["id"]
    desk.approve(case_id, "Ana", 1, {"total": "121.000,00"}, ["in_the_text"])
    assert [check.ok for check in store.checks(case_id, 1)].count(False) == 1
    with store._engine.connect() as base:
        who = base.execute(sql("SELECT who FROM readings ORDER BY version")).scalars().all()
    assert who == ["ai", "Ana"]


def test_an_unknown_supplier_is_added_first(desk):
    """No alcanza con confirmar: hay que darlo de alta, con sus datos a la vista."""
    stranger = Supplier("Limpieza Sur S.A.", "30-00000004-9", "ARS", None)
    paper = TEXT.replace(SUPPLIER.name, stranger.name).replace(SUPPLIER.tax_id, stranger.tax_id)
    desk._reader = lambda text: GOOD._replace(supplier=stranger.name, tax_id=stranger.tax_id)
    case_id = arrive(desk, draw(paper))["id"]
    everything = ["supplier", "account"]
    assert refused(desk.approve, case_id, "Ana", 1, {}, everything).reason == "unknown_supplier"
    desk.add_supplier("Ana", stranger)
    assert desk.show(case_id)[
        "reasons"
    ] == [  # ahora se la puede comparar, y no tiene cuenta anotada
        f"there is no bank account on file, and the paper says {SUPPLIER.account}"
    ]
    assert desk.approve(case_id, "Ana", 1, {}, ["account"])["state"] == "approved"


def test_signing_another_account_does_not_change_the_one_on_file(desk, store):
    other = "0000000900000000009999"
    desk._reader = lambda text: GOOD._replace(account=other)
    case_id = arrive(desk, draw(TEXT.replace(SUPPLIER.account, other)))["id"]
    desk.approve(case_id, "Ana", 1, {}, ["account"])
    assert store.suppliers()[1].account == SUPPLIER.account
    desk.change_account(1, "Ana", other)
    assert store.suppliers()[1].account == other


@pytest.mark.parametrize(
    "field, value",
    [
        ("number", "1' OR '1'='1"),
        ("number", None),
        ("total", "mucho"),
        ("total", "0,00"),
        ("net", "-5,00"),
        ("taxes", ("algo",)),
        ("issued", "31/02/2026"),
        ("due", "pronto"),
        ("currency", "libras"),
    ],
)
def test_what_cannot_be_understood_cannot_be_signed(desk, field, value):
    case_id = arrive(desk)["id"]
    everything = [check["rule"] for check in desk.show(case_id)["checks"]]
    error = refused(desk.approve, case_id, "Ana", 1, {field: value}, everything)
    assert error.reason == "cannot_use" and error.facts == {"field": field}


def test_trying_changes_nothing(desk):
    """Mientras la persona escribe, la página pregunta cómo quedaría. Eso no es firmar."""
    case_id = arrive(desk, WRONG_SUM)["id"]
    before = desk.show(case_id)
    tried = desk.try_out(case_id, 1, {"total": "121.000,00"})
    assert [check["rule"] for check in tried["checks"] if not check["ok"]] == ["in_the_text"]
    assert desk.show(case_id) == before and desk.sent == []


@pytest.mark.parametrize(
    "values",
    [
        {},
        {"total": "121.000,00"},
        {"taxes": ("12.000,00",)},
        {"supplier": "Nadie S.A."},
        {"net": "cien mil"},
        {"number": "%"},
    ],
)
def test_trying_says_what_signing_would_say(desk, values):
    case_id = arrive(desk, WRONG_SUM)["id"]
    tried = desk.try_out(case_id, 1, values)
    failed = [check["rule"] for check in tried["checks"] if not check["ok"]]
    if tried["blocked"]:
        error = refused(desk.approve, case_id, "Ana", 1, values, failed)
        assert {"reason": error.reason, **error.facts} == tried["blocked"]
    else:
        error = refused(desk.approve, case_id, "Ana", 1, values)
        assert error.facts == {"rules": failed}
        assert desk.approve(case_id, "Ana", 1, values, failed)["state"] == "approved"


def test_a_repeat_is_blocked_and_names_the_first(desk):
    first, second = arrive(desk), arrive(desk, mail_id="<2@supplier.test>")
    blocked = {"reason": "repeated", "case": str(first["id"])}
    assert desk.try_out(second["id"], 1, {})["blocked"] == blocked


def test_only_a_waiting_case_can_be_tried(desk):
    case_id = arrive(desk)["id"]
    assert refused(desk.try_out, case_id, 2, {}).reason == "changed"
    desk.approve(case_id, "Ana", 1)
    assert refused(desk.try_out, case_id, 1, {}).reason == "not_waiting"
    assert refused(desk.try_out, 99, 1, {}).reason == "not_found"


def test_every_failed_check_says_why_and_where(desk):
    case = desk.show(arrive(desk, WRONG_SUM)["id"])
    failed = [check for check in case["checks"] if not check["ok"]]
    assert [check["why"] for check in failed] == case["reasons"]
    assert failed[0]["fields"] == ["net", "taxes", "total"]
    assert all(
        check["why"] is None and not check["fields"] for check in case["checks"] if check["ok"]
    )


FAILED = [
    (Check("one_invoice", False, {"paper": "REMITO"}), []),
    (Check("one_invoice", False, {"photos": [2]}), []),
    (Check("one_invoice", False, {"numbers": ["1-1", "1-2"]}), ["number"]),
    (Check("one_invoice", False, {"numbers": []}), []),
    (Check("complete", False, {"missing": ["net"]}), ["net"]),
    (Check("in_the_text", False, {"missing": ["due", "total"]}), ["due", "total"]),
    (Check("in_the_text", False, {"missing": []}), []),
    (Check("adds_up", False, {}), ["net", "taxes", "total"]),
    (Check("adds_up", False, {"sum": "3", "total": "4"}), ["net", "taxes", "total"]),
    (Check("adds_up", False, {"sum": "3", "total": "3"}), ["net", "taxes", "total"]),
    (Check("dates", False, {"why": "not_a_date"}), ["issued", "due"]),
    (Check("dates", False, {"why": "two_ways", "dates": ["due"]}), ["due"]),
    (Check("dates", False, {"why": "future"}), ["issued"]),
    (Check("dates", False, {"why": "too_old"}), ["issued"]),
    (Check("dates", False, {"why": "due_before_issued"}), ["issued", "due"]),
    (Check("supplier", False, {"why": "currency"}), ["currency"]),
    (Check("supplier", False, {"why": "mismatch"}), ["supplier", "tax_id"]),
    (Check("supplier", False, {"why": "unknown"}), ["supplier", "tax_id"]),
    (Check("not_seen", False, {"case": 1}), ["tax_id", "number"]),
    (Check("not_seen", False, {}), ["tax_id", "number"]),
    (Check("account", False, {}), ["account"]),
    (Check("account", False, {"why": "cannot_read_it"}), ["account"]),
    (Check("account", False, {"strange": ["99"]}), ["account"]),
    (Check("account", False, {"strange": ["99"], "on_file": "11"}), ["account"]),
    (Check("limit", False, {"sign_above": "1000"}), ["total"]),
]


@pytest.mark.parametrize(("check", "fields"), FAILED)
def test_every_rule_points_at_what_to_look(check, fields):
    assert where(check) == fields


@pytest.mark.parametrize("check", [check for check, _ in FAILED])
def test_every_reason_is_said_in_both_languages(check):
    """El mismo motivo, con los mismos datos adentro. El inglés es el que se compara al firmar."""
    said = explained(check)
    assert said["why"] == why(check, "en") and said["why_es"] == why(check, "es")
    assert said["why"] != said["why_es"]
    assert "{" not in said["why"] + said["why_es"]
    english, spanish = (re.sub(r"[^\d-]", "", said[key]) for key in ("why", "why_es"))
    assert english == spanish  # los puntos y las comas de un importe sí cambian


def test_in_spanish_the_amounts_are_written_like_on_the_paper():
    facts = {"sum": "754941.58", "total": "1000", "net": "1", "taxes": ["1"]}
    said = why(Check("adds_up", False, facts), "es")
    assert said == "el neto más los impuestos da 754.941,58 y el total dice 1.000"
    limit = Check("limit", False, {"sign_above": "1000000"})
    assert why(limit, "es") == "pasa de 1.000.000"
    assert why(limit) == "it is over 1000000"


def test_no_reason_is_left_without_a_case():
    """Cada motivo de la tabla sale en algún caso de arriba: si no, nadie revisó cómo se lee."""
    assert {motive(check)[0] for check, _ in FAILED} == set(WHY)


def test_what_a_stranger_wrote_is_never_a_template():
    check = Check("one_invoice", False, {"paper": "{paper} {0} {missing}"})
    for lang in LANGS:
        assert "{paper} {0} {missing}" in why(check, lang)


def test_the_list_says_the_reasons_in_both_languages(desk):
    wrong = arrive(desk, WRONG_SUM)["id"]
    broken = arrive(desk, b"nada", "<2@x.test>")["id"]
    rows = {row["id"]: row for row in desk.rows(["waiting"])}
    case = desk.show(wrong)
    failed = [check["why_es"] for check in case["checks"] if not check["ok"]]
    assert rows[wrong]["reasons_es"] == case["reasons_es"] == failed
    assert rows[broken]["reasons_es"] == ["el PDF está dañado"]


def test_who_signs_is_on_the_list(desk):
    case_id = arrive(desk)["id"]
    for action, rest in ((desk.approve, ()), (desk.reject, ("no",))):
        assert refused(action, case_id, "Nadie", 1, *rest).reason == "unknown_reviewer"


def test_rejecting_needs_a_reason(desk):
    case_id = arrive(desk)["id"]
    assert refused(desk.reject, case_id, "Ana", 1, "  ").reason == "needs_a_reason"
    case = desk.reject(case_id, "Ana", 1, "not ours")
    assert case["state"] == "rejected" and case["history"][-1]["facts"] == {"reason": "not ours"}


def test_the_database_refuses_two_signed_with_the_same_number(desk, store):
    """Aunque el control fallara, la base no deja: es lo que evita pagar dos veces."""
    first, second = arrive(desk), arrive(desk, mail_id="<2@supplier.test>")
    desk.approve(first["id"], "Ana", 1)
    case, signed = store.case(second["id"]), store.case(first["id"])
    with pytest.raises(NumberTaken):
        store.approve(case.id, 1, "Ana", case.reading, [], signed.final, {})
    assert store.case(second["id"]).state == "waiting"


def test_same_number_written_another_way_is_the_same(desk):
    first = arrive(desk)
    desk.approve(first["id"], "Ana", 1)
    second = arrive(desk, with_number("00003-00001207"), "<2@supplier.test>")
    error = refused(desk.approve, second["id"], "Ana", 1)
    assert error.reason == "repeated" and error.facts == {"case": str(first["id"])}


@pytest.mark.parametrize("change", ["UPDATE history SET who = 'nadie'", "DELETE FROM history"])
def test_the_history_only_grows(desk, store, change):
    arrive(desk)
    with pytest.raises(DBAPIError, match="only grows"), store._engine.begin() as base:
        base.execute(sql(change))


# --- Cargar -----------------------------------------------------------------------------------


def test_loading_is_confirmed_with_what_was_saved(desk):
    case_id = arrive(desk)["id"]
    assert refused(desk.entry, case_id).reason == "not_approved"
    desk.approve(case_id, "Ana", 1)
    entry = desk.entry(case_id)
    assert entry["go"] and entry["invoice"]["create"]["ref_supplier"] == "0003-00001207"
    assert desk.loaded(case_id, SAVED)["erp_id"] == 9
    assert desk.loaded(case_id, SAVED)["state"] == "loaded"  # si lo cuenta dos veces, da igual
    assert refused(desk.loaded, case_id, SAVED | {"id": 10}).reason == "not_approved"
    assert desk.entry(case_id) == {"id": case_id, "go": False}


def test_if_something_else_was_saved_it_is_not_loaded(desk):
    case_id = arrive(desk)["id"]
    desk.approve(case_id, "Ana", 1)
    error = refused(desk.loaded, case_id, SAVED | {"total_ttc": "1.00"})
    assert error.reason == "does_not_match" and error.facts["differs_in"] == ["total"]
    case = desk.show(case_id)
    assert case["state"] == "approved" and case["history"][-1]["what"] == "load_refused"


def test_the_reminder_counts_what_is_left(desk):
    assert desk.daily_check() == {
        "missed": 0,
        "waiting": 0,
        "approved": [],
        "notify": False,
        "notice": None,
    }
    first = arrive(desk)
    arrive(desk, with_number("0003-00001208"), "<2@supplier.test>")
    desk.approve(first["id"], "Ana", 1)
    left = desk.daily_check()
    assert left["waiting"] == 1 and left["approved"] == [first["id"]] and left["notify"]
    assert "Waiting for a person: 1" in left["notice"]["text"]


def test_nobody_asks_for_a_case_that_does_not_exist(desk):
    for action in (desk.show, desk.entry, desk.noticed, desk.summary):
        assert refused(action, 99).reason == "not_found"


def test_strangers_cannot_forge_a_notice(desk):
    """El asunto lo escribe cualquiera: no puede agregar renglones al aviso ni órdenes a la terminal."""
    trick = "hola\r\nBcc: otro@mail.test\x1b[2J"
    answer = desk.take_in(b"nada", "a\nb.pdf", "<3@x>", "x@y.test\n", trick)
    assert "\n" not in answer["notice"]["subject"]
    assert not any(line.startswith("Bcc") for line in answer["notice"]["text"].splitlines())
    assert "\x1b" not in answer["notice"]["text"] + desk.summary(answer["id"])
