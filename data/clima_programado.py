"""
Clima recolectado por GitHub Actions (.github/workflows/clima.yml).

Open-Meteo limita por IP y la de Render es compartida (error 429). Un proceso
programado consulta una vez por hora todas las zonas y publica `clima.json` en
la rama `datos`; el panel lee ese archivo. Si falta o está viejo, devuelve None
y el conector consulta Open-Meteo directamente.
"""
import logging
import os
from datetime import datetime, timedelta, timezone

import requests

log = logging.getLogger("argo.clima")

URL_DATOS = os.environ.get(
    "CLIMA_URL",
    "https://raw.githubusercontent.com/chavobutassi/ARGO-dashboard/datos/clima.json",
)
DIAS_PASADOS = 30
MAX_ANTIGUEDAD = timedelta(hours=6)
_CACHE_LOCAL = timedelta(minutes=10)

# Zonas que ofrece el selector del panel
ZONAS = [(-33.0, -61.0), (-33.5, -63.5), (-31.5, -61.5), (-32.0, -58.5),
         (-35.0, -60.0), (-36.5, -64.5), (-27.0, -61.0)]

_cache: dict = {}


def clave(lat: float, lon: float) -> str:
    return f"{lat:.2f},{lon:.2f}"


def _descargar() -> dict | None:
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
        log.warning(f"Clima programado no disponible ({e})")
        return None


def respuesta_guardada(lat: float, lon: float) -> dict | None:
    """Respuesta de Open-Meteo (30 días + 7 de pronóstico) si es reciente."""
    datos = _descargar()
    try:
        obtenido = datetime.fromisoformat(datos["obtenido"])
        if datetime.now(timezone.utc) - obtenido > MAX_ANTIGUEDAD:
            return None
        return datos["zonas"][clave(lat, lon)]
    except Exception:
        return None


def solo_pronostico(cuerpo: dict) -> dict:
    """Recorta los días pasados: deja hoy y los siguientes."""
    diario = {k: v[DIAS_PASADOS:] for k, v in cuerpo["daily"].items()}
    return {**cuerpo, "daily": diario}
