"""
Precios de Chicago (12 meses) recolectados por GitHub Actions.

Yahoo responde 429 a la IP compartida de Render. El mismo workflow del clima
publica `mercado.json` en la rama `datos`; si falta o está viejo, el conector
consulta Yahoo directamente.
"""
import logging
import os
from datetime import datetime, timedelta, timezone

import requests

log = logging.getLogger("argo.mercado")

URL_DATOS = os.environ.get(
    "MERCADO_URL",
    "https://raw.githubusercontent.com/chavobutassi/ARGO-dashboard/datos/mercado.json",
)
SIMBOLOS = {"ZS=F": "soja", "ZC=F": "maiz", "ZW=F": "trigo"}
MAX_ANTIGUEDAD = timedelta(hours=6)
_CACHE_LOCAL = timedelta(minutes=10)
_cache: dict = {}


def url_yahoo(simbolo: str) -> str:
    return ("https://query1.finance.yahoo.com/v8/finance/chart/"
            f"{simbolo}?interval=1d&range=1y")


def descargar() -> dict | None:
    ahora = datetime.now(timezone.utc)
    if _cache and ahora - _cache["ts"] < _CACHE_LOCAL:
        return _cache["datos"]
    try:
        resp = requests.get(URL_DATOS, timeout=8)
        resp.raise_for_status()
        datos = resp.json()
        _cache.update(ts=ahora, datos=datos)
        return datos
    except Exception as e:
        log.info(f"Mercado programado no disponible ({e})")
        return None


def respuesta_guardada(simbolo: str) -> dict | None:
    """Respuesta de Yahoo para el símbolo si la recolección es reciente."""
    datos = descargar()
    try:
        obtenido = datetime.fromisoformat(datos["obtenido"])
        if datetime.now(timezone.utc) - obtenido > MAX_ANTIGUEDAD:
            return None
        return datos["simbolos"][simbolo]
    except Exception:
        return None
