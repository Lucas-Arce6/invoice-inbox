"""Baja de n8n los flujos como están en la pantalla y los guarda en `flows/`.

    python export_flows.py

Hace falta después de cambiar un flujo a mano: `docker compose up` carga lo que está en `flows/`, y lo
que no se bajó se pierde (queda una copia adentro de n8n, ver circuit/n8n/setup.sh). Las claves no
viajan: n8n las guarda aparte, y acá solo queda el nombre de cada una.
"""

import json
import subprocess
from pathlib import Path

HERE = Path(__file__).parent
FLOWS = HERE / "flows"
KEPT = ("id", "name", "nodes", "connections", "settings")  # lo demás es de esa instalación
ASK = "n8n export:workflow --all --output=/tmp/flows.json >&2 && cat /tmp/flows.json"


def tidy(flow: dict) -> dict:
    """Lo que define al flujo, sin fechas, versiones ni datos de prueba pegados."""
    return {name: flow[name] for name in KEPT}


def as_text(flow: dict) -> str:
    return json.dumps(tidy(flow), indent=2, ensure_ascii=False) + "\n"


def main() -> None:
    command = ["docker", "compose", "exec", "-T", "n8n", "sh", "-c", ASK]
    done = subprocess.run(command, cwd=HERE, capture_output=True, check=False)
    if done.returncode:
        raise SystemExit(f"n8n no contestó: {done.stderr.decode('utf-8', 'replace')[-500:]}")
    saved = {json.loads(path.read_text("utf-8"))["id"]: path for path in FLOWS.glob("*.json")}
    for flow in json.loads(done.stdout.decode("utf-8")):
        path = saved.get(flow["id"])
        if path is None:
            print(f"{flow['name']!r} no está en flows/: lo salteo.")
        elif path.read_text("utf-8") == as_text(flow):
            print(f"{path.name}: igual.")
        else:
            path.write_text(as_text(flow), "utf-8", newline="\n")
            print(f"{path.name}: actualizado.")


if __name__ == "__main__":
    main()
