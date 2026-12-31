"""
Calendario de siembra y cosecha de los cuatro cultivos de ARGO.

Los meses se transcriben sin cambios del "Calendario de los principales cultivos"
(CEP XXI sobre la base del Ministerio de Agricultura, Ganadería y Pesca de la
Nación, junio 2020). Es un calendario NACIONAL de referencia: las fechas cambian
según la zona y el año. No interviene en el score de venta ni en los riesgos.
"""
from datetime import datetime, timedelta, timezone

FUENTE = "CEP XXI / Ministerio de Agricultura (calendario nacional, junio 2020)"
URL = ("https://www.argentina.gob.ar/sites/default/files/2021/09/"
       "informe_de_coyuntura_agricola_-_junio_2020_0.pdf")

MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio",
         "agosto", "septiembre", "octubre", "noviembre", "diciembre"]

# Meses 1-12. "estacion_*" resume esos mismos meses (hemisferio sur).
CALENDARIO = {
    "trigo":   {"siembra": (5, 6, 7, 8),           "cosecha": (11, 12, 1),
                "desarrollo": (9, 10),
                "estacion_siembra": "otoño–invierno (may–ago)",
                "estacion_cosecha": "fin de primavera–verano (nov–ene)"},
    "girasol": {"siembra": (8, 9, 10, 11, 12),     "cosecha": (1, 2, 3, 4),
                "desarrollo": (),
                "estacion_siembra": "fin de invierno–primavera (ago–dic)",
                "estacion_cosecha": "verano–otoño (ene–abr)"},
    "maiz":    {"siembra": (9, 10, 11, 12, 1, 2),  "cosecha": (3, 4, 5, 6, 7, 8),
                "desarrollo": (),
                "estacion_siembra": "primavera–verano (sep–feb)",
                "estacion_cosecha": "otoño–invierno (mar–ago)"},
    "soja":    {"siembra": (11, 12, 1),            "cosecha": (4, 5, 6),
                "desarrollo": (2, 3),
                "estacion_siembra": "fin de primavera–verano (nov–ene)",
                "estacion_cosecha": "otoño (abr–jun)"},
}


def mes_actual() -> int:
    """Mes en la Argentina (UTC-3), aunque el servidor esté en otra zona horaria."""
    return datetime.now(timezone(timedelta(hours=-3))).month


def etapa(cultivo: str, mes: int) -> str:
    """'Siembra', 'Cosecha', 'Desarrollo' o 'Sin labores' según el calendario."""
    c = CALENDARIO[cultivo]
    if mes in c["siembra"]:
        return "Siembra"
    if mes in c["cosecha"]:
        return "Cosecha"
    if mes in c["desarrollo"]:
        return "Desarrollo"
    return "Sin labores"


def estado_cosecha(cultivo: str, mes: int, clima_ok):
    """
    Estado de la cosecha que se muestra en pantalla. El clima solo decide
    'Abierta' o 'Cerrada' cuando el mes es de cosecha.
    """
    if mes not in CALENDARIO[cultivo]["cosecha"]:
        return "Fuera de época"
    if clima_ok is None:
        return "N/D"
    return "Abierta" if clima_ok else "Cerrada"
