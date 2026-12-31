"""Descarga el clima de todas las zonas en una sola consulta a Open-Meteo."""
import json
import os
import sys
import time
from datetime import datetime, timezone

import requests

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from data.clima_programado import DIAS_PASADOS, ZONAS, clave  # noqa: E402

PARAMS = {
    "latitude": ",".join(str(lat) for lat, _ in ZONAS),
    "longitude": ",".join(str(lon) for _, lon in ZONAS),
    "current": "temperature_2m,precipitation,wind_speed_10m,weather_code,"
               "relative_humidity_2m,soil_moisture_0_to_1cm",
    "daily": "precipitation_sum,temperature_2m_max,temperature_2m_min,"
             "et0_fao_evapotranspiration,precipitation_probability_max",
    "past_days": DIAS_PASADOS,
    "forecast_days": 7,
    "timezone": "America/Argentina/Buenos_Aires",
}


def descargar(intentos: int = 4) -> list:
    for n in range(intentos):
        try:
            resp = requests.get("https://api.open-meteo.com/v1/forecast",
                                params=PARAMS, timeout=30)
            resp.raise_for_status()
            return resp.json()
        except requests.RequestException as e:
            if n == intentos - 1:
                raise
            print(f"Intento {n + 1} falló ({e}); reintento", file=sys.stderr)
            time.sleep(30 * (n + 1))


def main(destino: str) -> None:
    zonas = descargar()
    if len(zonas) != len(ZONAS):
        raise SystemExit(f"Se esperaban {len(ZONAS)} zonas y llegaron {len(zonas)}")
    salida = {
        "obtenido": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "fuente": "Open-Meteo (CC-BY 4.0)",
        "zonas": {clave(*z): cuerpo for z, cuerpo in zip(ZONAS, zonas)},
    }
    with open(destino, "w", encoding="utf-8") as f:
        json.dump(salida, f, separators=(",", ":"))
    print(f"OK: {len(zonas)} zonas")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "clima.json")
