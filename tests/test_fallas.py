"""Regresiones: panel de precios Chicago y puntaje parcial de venta."""
import os
import sys
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from data import mercado_programado  # noqa: E402
from data.connectors_global import ConectorGlobal  # noqa: E402
from data.unidades import FACTOR_CENTAVOS_BU_A_USD_TN  # noqa: E402

DIA = 86400
serie = {"chart": {"result": [{
    "meta": {"regularMarketPrice": 1100.0, "regularMarketTime": 10 * DIA + 3600,
             "gmtoffset": 0, "chartPreviousClose": 500.0},
    "timestamp": [8 * DIA, 9 * DIA, 10 * DIA],
    "indicators": {"quote": [{"close": [900.0, 1000.0, 1100.0]}]},
}]}}
mercado_programado._cache.update(
    ts=datetime.now(timezone.utc),
    datos={"obtenido": datetime.now(timezone.utc).isoformat(), "simbolos": {"ZS=F": serie}})

factor = FACTOR_CENTAVOS_BU_A_USD_TN["soja"]
precio, previo = ConectorGlobal()._fetch_cbot_con_variacion("ZS=F", factor)
# Usa lo recolectado y compara contra la rueda anterior, no contra hace un año
assert (precio, previo) == (1100.0 * factor, 1000.0 * factor), (precio, previo)
print("TODO OK")
