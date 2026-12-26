"""Cómo se arma el circuito: nada escucha hacia afuera, versiones fijas y ninguna clave a la vista."""

import re
from pathlib import Path

import pytest

import make_keys
from make_keys import fill, random_key
from serve import database, settings

HERE = Path(__file__).parent.parent
COMPOSE = [(HERE / name).read_text("utf-8") for name in ("compose.yaml", "compose.gpu.yaml")]
VARIABLE = re.compile(r"\$\{(\w+)([^}]*)\}")


def names_in(example: str) -> set[str]:
    return set(re.findall(r"^(\w+)=", example, re.MULTILINE))


def test_every_port_listens_only_on_this_computer():
    ports = [port for text in COMPOSE for port in re.findall(r'"([\d.:]+:\d+)"', text)]
    assert len(ports) == 6
    assert all(port.startswith("127.0.0.1:") for port in ports)
    assert "network_mode" not in COMPOSE[0]


def test_every_image_has_a_fixed_version():
    images = re.findall(r"^\s+image: (\S+)", COMPOSE[0], re.MULTILINE)
    images.remove("invoice-inbox-api")  # la que se arma acá
    images += re.findall(r"^FROM (\S+)", (HERE / "Dockerfile").read_text("utf-8"), re.MULTILINE)
    assert len(images) == 6
    assert all(re.search(r":\d+\.\d+", image) for image in images), images


def test_every_variable_is_in_the_example_or_has_a_value():
    names = names_in((HERE / ".env.example").read_text("utf-8"))
    for text in COMPOSE:
        for name, rest in VARIABLE.findall(text):
            assert name in names or rest.startswith(("-", ":-")), name


def test_the_example_brings_no_values():
    example = (HERE / ".env.example").read_text("utf-8")
    assert not re.findall(r"^\w+=\S+", example, re.MULTILINE)


def test_keys_are_all_different():
    example = (HERE / ".env.example").read_text("utf-8")
    keys = re.findall(r"^\w+=(.*)$", fill(example), re.MULTILINE)
    assert len(keys) == len(names_in(example)) == len(set(keys))
    assert all(re.fullmatch(r"[A-Za-z0-9]{32}", key) for key in keys)
    assert random_key() != random_key()


def test_keys_already_made_are_never_replaced(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(make_keys, "KEYS", tmp_path / "keys")
    make_keys.main()
    before = (tmp_path / "keys").read_text("utf-8")
    with pytest.raises(SystemExit):
        make_keys.main()
    assert (tmp_path / "keys").read_text("utf-8") == before
    printed = capsys.readouterr().out
    assert not any(value and value in printed for value in settings_in(before))


def settings_in(text: str) -> list[str]:
    return [line.split("=", 1)[1] for line in text.splitlines() if "=" in line and line[0] != "#"]


def test_settings_come_from_the_file_and_the_environment_wins(tmp_path, monkeypatch):
    file = tmp_path / "keys"
    file.write_text("# nota=1\nDB_PASSWORD=a=b\nHOOK_KEY=file\n", "utf-8")
    monkeypatch.setenv("HOOK_KEY", "outside")
    values = settings(file)
    assert values["DB_PASSWORD"] == "a=b" and values["HOOK_KEY"] == "outside"
    assert "# nota" not in values
    assert "INBOX_API_KEY" not in settings(tmp_path / "missing") or "INBOX_API_KEY" in values


def test_the_database_is_the_one_in_docker_unless_told():
    url = database({"INBOX_DB_PASSWORD": "p@ss/word"})
    assert (url.host, url.port, url.database) == ("127.0.0.1", 54320, "inbox")
    assert "p@ss/word" not in str(url)
    assert database({"INBOX_DB_PASSWORD": "x", "DB_HOST": "db", "DB_PORT": "5432"}).host == "db"


def test_the_box_takes_only_what_it_needs():
    ignored = (HERE / ".dockerignore").read_text("utf-8").splitlines()
    rules = [line for line in ignored if line and not line.startswith("#")]
    assert rules[0] == "*" and not any(".env" in rule for rule in rules)
    dockerfile = (HERE / "Dockerfile").read_text("utf-8")
    assert re.search(r"^USER (?!root)", dockerfile, re.MULTILINE)


def test_the_box_runs_the_versions_that_were_measured():
    """Una sola lista: los tests corren con las mismas versiones que van a la caja."""
    outside = (HERE / "requirements.txt").read_text("utf-8").splitlines()
    assert "-r requirements-docker.txt" in outside
    inside = (HERE / "requirements-docker.txt").read_text("utf-8").splitlines()
    rules = [line for line in inside if not line.startswith("#")]
    assert rules and all(re.fullmatch(r"[\w\[\]-]+==[\d.]+", rule) for rule in rules)


def test_scripts_for_linux_keep_linux_line_ends():
    for path in (HERE / "circuit").rglob("*.*"):
        assert b"\r" not in path.read_bytes(), path.name
