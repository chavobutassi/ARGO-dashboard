"""
Derechos de exportación de granos (Argentina) según fecha.

Cronograma del Decreto 423/2026 (BO 03/06/2026). Cada tupla es
(vigente desde, alícuota en %). Verificar ante cualquier cambio de norma:
el panel permite además reemplazar el valor a mano.
"""
from datetime import date, datetime, timedelta, timezone

def _meses(anio, desde_pct, paso):
    return [(date(anio, m, 1), round(desde_pct - paso * m, 2)) for m in range(1, 13)]

CRONOGRAMA = {
    "soja": [(date(2026, 6, 1), 24.0), *_meses(2027, 24.0, 0.25), *_meses(2028, 21.0, 0.5)],
    "maiz": [(date(2026, 6, 1), 8.5),
             (date(2027, 1, 1), 8.25), (date(2027, 4, 1), 8.0),
             (date(2027, 7, 1), 7.75), (date(2027, 10, 1), 7.5),
             (date(2028, 1, 1), 7.0), (date(2028, 4, 1), 6.5),
             (date(2028, 7, 1), 6.0), (date(2028, 10, 1), 5.5)],
    "trigo": [(date(2026, 6, 1), 5.5)],
    "girasol": [(date(2026, 6, 1), 4.5), (date(2027, 1, 1), 4.25), (date(2027, 7, 1), 4.0),
                (date(2028, 1, 1), 3.5), (date(2028, 7, 1), 3.0)],
}
NORMA = "Decreto 423/2026"


def hoy_argentina() -> date:
    return datetime.now(timezone(timedelta(hours=-3))).date()


def retenciones_vigentes(fecha: date | None = None) -> dict:
    """{grano: fracción} vigente en `fecha` (por defecto, hoy en Argentina)."""
    fecha = fecha or hoy_argentina()
    vigentes = {}
    for grano, tramos in CRONOGRAMA.items():
        aplicables = [pct for desde, pct in tramos if desde <= fecha] or [tramos[0][1]]
        vigentes[grano] = round(aplicables[-1] / 100, 4)
    return vigentes
