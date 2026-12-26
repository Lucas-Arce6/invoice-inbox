"""Inventa las claves del circuito y las guarda en `.env`, al lado de este archivo.

    python make_keys.py

Son contraseñas al azar que solo sirven en esta compu: no hay que registrarse en ningún lado. El
archivo queda fuera de git. Si ya existe no lo pisa, porque las bases ya guardadas usan esas claves.
"""

import secrets
import string
from pathlib import Path

HERE = Path(__file__).parent
EXAMPLE, KEYS = HERE / ".env.example", HERE / ".env"
LETTERS = string.ascii_letters + string.digits  # sin signos: van adentro de direcciones y archivos


def random_key(length: int = 32) -> str:
    """Una clave al azar. Lleva seguro una mayúscula, una minúscula y una cifra: n8n lo pide."""
    while True:
        key = "".join(secrets.choice(LETTERS) for _ in range(length))
        if (
            any(c.isupper() for c in key)
            and any(c.islower() for c in key)
            and any(map(str.isdigit, key))
        ):
            return key


def fill(example: str) -> str:
    """El ejemplo con una clave distinta en cada renglón que termina en `=`."""
    lines = example.splitlines()
    return "\n".join(line + random_key() if line.endswith("=") else line for line in lines) + "\n"


def main() -> None:
    try:
        with KEYS.open("x", encoding="utf-8", newline="\n") as file:
            file.write(fill(EXAMPLE.read_text("utf-8")))
    except FileExistsError:
        raise SystemExit(f"Ya hay claves en {KEYS}: no las toco.") from None
    print(f"Guardé las claves en {KEYS}. La de entrar a n8n es N8N_PASSWORD.")


if __name__ == "__main__":
    main()
