"""Descarga 12 meses de precios de Chicago. Falla si no llegan todos."""
import json
import os
import sys
import time
from datetime import datetime, timezone

import requests

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from data.mercado_programado import SIMBOLOS, url_yahoo  # noqa: E402

CABECERAS = {"User-Agent": "Mozilla/5.0 (ARGO-DataConnector)"}


def descargar(simbolo: str, intentos: int = 4) -> dict:
    for n in range(intentos):
        try:
            resp = requests.get(url_yahoo(simbolo), headers=CABECERAS, timeout=30)
            resp.raise_for_status()
            cuerpo = resp.json()
            if not cuerpo["chart"]["result"][0]["meta"]["regularMarketPrice"] > 0:
                raise ValueError("precio no válido")
            return cuerpo
        except (requests.RequestException, ValueError, KeyError, TypeError, IndexError) as e:
            if n == intentos - 1:
                raise
            print(f"{simbolo}: intento {n + 1} falló ({e})", file=sys.stderr)
            time.sleep(30 * (n + 1))


def main(destino: str) -> None:
    # Todo o nada: una descarga incompleta no reemplaza el archivo anterior
    simbolos = {s: descargar(s) for s in SIMBOLOS}
    salida = {
        "obtenido": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "fuente": "Yahoo Finance / CBOT",
        "simbolos": simbolos,
    }
    with open(destino, "w", encoding="utf-8") as f:
        json.dump(salida, f, separators=(",", ":"))
    print(f"OK: {len(simbolos)} símbolos")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "mercado.json")
