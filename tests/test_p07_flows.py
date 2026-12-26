"""Los flujos guardados de n8n: sin claves, con reintentos y sin poder confirmar ni pagar nada."""

import json
import re
from pathlib import Path

import pytest

from export_flows import as_text, tidy

HERE = Path(__file__).parent.parent
FILES = sorted((HERE / "flows").glob("*.json"))
FLOWS = {path.name[0]: json.loads(path.read_text("utf-8")) for path in FILES}
NODES = [(number, node) for number, flow in FLOWS.items() for node in flow["nodes"]]
REQUESTS = [node for _, node in NODES if node["type"].endswith(".httpRequest")]
MAILS = [node for _, node in NODES if node["type"].endswith(".emailSend")]


def test_there_are_four_and_the_first_three_call_the_fourth_when_they_fail():
    assert list(FLOWS) == ["1", "2", "3", "4"]
    for number in "123":
        assert FLOWS[number]["settings"]["errorWorkflow"] == FLOWS["4"]["id"]
    assert "errorWorkflow" not in FLOWS["4"]["settings"]


@pytest.mark.parametrize("path", FILES, ids=lambda path: path.stem)
def test_no_keys_travel_with_the_flows(path):
    text = path.read_text("utf-8")
    flow = json.loads(text)
    assert text == as_text(flow), "no quedó como lo escribe export_flows.py"
    assert not re.search(r"(?i)password|dolapikey|x-api-key|authorization|pinData", text)
    for node in flow["nodes"]:
        for credential in node.get("credentials", {}).values():
            assert set(credential) == {"id", "name"}
    # Una clave al azar es un montón de letras y cifras seguidas.
    known = {node.get("webhookId") for node in flow["nodes"]}
    for word in set(re.findall(r"[A-Za-z0-9+/_]{24,}", text)) - known:
        assert not re.search(r"\d", word), "esto parece una clave"


def test_every_credential_is_one_that_the_setup_creates():
    created = set(re.findall(r"inbox\w{11}", (HERE / "circuit/n8n/setup.sh").read_text("utf-8")))
    used = {c["id"] for _, node in NODES for c in node.get("credentials", {}).values()}
    assert used == created and len(created) == 5


def test_every_request_and_every_mail_tries_five_times():
    assert len(REQUESTS) >= 10 and len(MAILS) == 4
    for node in REQUESTS + MAILS:
        assert (node["retryOnFail"], node["maxTries"]) == (True, 5), node["name"]
        assert node["waitBetweenTries"] == 5000, node["name"]


def allowed_in_erp() -> list[tuple[str, set[str]]]:
    """Lo que deja pasar only-drafts.conf: dirección y métodos."""
    conf = (HERE / "circuit/dolibarr/only-drafts.conf").read_text("utf-8")
    first, *rest = re.findall(r'<LocationMatch "([^"]+)">(.*?)</LocationMatch>', conf, re.DOTALL)
    assert first[0] == "/api(/|$)" and first[1].strip() == "Require all denied"
    rules = []
    for where, inside in rest:
        assert "<RequireAll>" in inside and "-z req('X-HTTP-Method-Override')" in inside
        # `?http_method=PUT` cambia el pedido: donde hay algo para cambiar, no va ningún agregado.
        assert ("[0-9]+" in where) == ("-z %{QUERY_STRING}" in inside)
        rules.append((where, set(re.search(r"Require method (.+)", inside)[1].split())))
    return rules


def test_requests_go_only_to_our_api_and_to_what_the_erp_lets_through():
    for node in REQUESTS:
        given = node["parameters"]
        url = re.sub(r"\{\{.+?\}\}", "7", given["url"].removeprefix("="))
        assert url.startswith(("http://api:8070/api/", "http://erp/api/")), node["name"]
        if url.startswith("http://erp"):
            path = url.removeprefix("http://erp")
            methods = [ok for where, ok in allowed_in_erp() if re.search(where, path)]
            assert methods and given["method"] in methods[0], node["name"]


def test_the_erp_gate_only_opens_for_looking_and_for_drafts():
    def passes(method, path):
        return any(re.search(where, path) and method in ok for where, ok in allowed_in_erp())

    base = "/api/index.php"
    assert passes("GET", f"{base}/supplierinvoices/7") and passes("POST", f"{base}/thirdparties")
    for method, path in (
        ("POST", "/supplierinvoices/7/validate"),
        ("POST", "/supplierinvoices/7/payments"),
        ("PUT", "/supplierinvoices/7"),
        ("DELETE", "/supplierinvoices/7"),
        ("DELETE", "/thirdparties"),
        ("GET", "/users"),
        ("GET", "/supplierinvoices/7/"),
    ):
        assert not passes(method, base + path), path


def test_the_second_try_does_not_wait_for_the_reminder():
    """n8n hace primero la rama de más arriba: si falla el mail, lo aprobado ya se volvió a cargar."""
    height = {node["name"]: node["position"][1] for node in FLOWS["3"]["nodes"]}
    assert height["One item per approved"] < height["Anything to say?"]


def test_mails_stay_in_the_office():
    for node in MAILS:
        given = node["parameters"]
        assert given["toEmail"] == "office@desk.test"
        assert given["options"]["appendAttribution"] is False and given["emailFormat"] == "text"


def test_the_mailbox_does_not_forget_what_came_while_it_was_off():
    (inbox,) = [node for _, node in NODES if node["type"].endswith(".emailReadImap")]
    assert inbox["parameters"]["options"]["trackLastMessageId"] is False
    assert "UNSEEN" in inbox["parameters"]["options"]["customEmailConfig"]


def test_every_door_from_outside_asks_for_the_key():
    doors = [node for _, node in NODES if node["type"].endswith(".webhook")]
    assert {node["parameters"]["path"] for node in doors} == {
        "invoice-approved",
        "invoice-reminder",
    }
    assert all(node["parameters"]["authentication"] == "headerAuth" for node in doors)


def test_every_arrow_goes_somewhere():
    for flow in FLOWS.values():
        names = [node["name"] for node in flow["nodes"]]
        assert len(names) == len(set(names))
        for start, ways in flow["connections"].items():
            assert start in names
            for way in ways["main"]:
                assert all(arrow["node"] in names for arrow in way)


def test_exporting_leaves_out_what_belongs_to_one_installation():
    raw = FLOWS["4"] | {"active": True, "pinData": {"a": 1}, "createdAt": "2026-12-26"}
    assert tidy(raw) == FLOWS["4"]
