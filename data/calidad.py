"""
Calidad de datos: estado real de cada fuente que alimenta el panel.

Cada fuente se consulta con un conector nuevo (sin caché). El motivo de una
falla se toma de la advertencia que registra el propio conector.
"""
import logging
import os
import threading
from concurrent.futures import ThreadPoolExecutor, wait
from datetime import datetime, timedelta, timezone

from data import clima_programado, mercado_programado
from data.connectors import ConectorDatos, consultar_gasoil
from data.connectors_agro import ConectorAgro
from data.connectors_global import ConectorGlobal

OK = "OK"
ATRASADA = "ATRASADA"
PARCIAL = "PARCIAL"
REFERENCIA = "REFERENCIA"
NO_CONFIGURADA = "NO CONFIGURADA"
SIN_DATOS = "SIN DATOS"
SIN_FUENTE = "SIN FUENTE"

_HORA_AR = timezone(timedelta(hours=-3))
_VIGENCIA = timedelta(minutes=10)
_PLAZO = 20          # s; por debajo del corte de gunicorn (30 s)
_cache: dict = {}
_lock = threading.Lock()


class _Motivos(logging.Handler):
    """Junta las advertencias del hilo que está consultando."""

    def __init__(self):
        super().__init__(logging.WARNING)
        self.hilo = threading.get_ident()
        self.mensajes: list[str] = []

    def emit(self, record):
        if record.thread == self.hilo:
            self.mensajes.append(record.getMessage())


def _resumir(mensaje: str) -> str:
    """Mensaje corto y sin URLs (pueden llevar parámetros o claves)."""
    texto = mensaje.split(" for url")[0].split("http")[0].strip(" (:—-")
    return texto[:120]


def _r(estado, ultimo_dato=None, registros=None, detalle=""):
    return {"estado": estado, "ultimo_dato": ultimo_dato,
            "registros": registros, "detalle": detalle}


def _clima():
    guardado = clima_programado._descargar() or {}
    vivo = ConectorDatos().clima_actual(-33.0, -61.0, "control")
    if vivo.get("temperatura_c") is None:
        return _r(SIN_DATOS)
    try:
        obtenido = datetime.fromisoformat(guardado["obtenido"])
        zonas = len(guardado["zonas"])
    except (KeyError, TypeError, ValueError):
        return _r(ATRASADA, detalle="Sin recolección programada; se consulta directo")
    fecha = obtenido.astimezone(_HORA_AR).strftime("%d/%m %H:%M")
    if datetime.now(timezone.utc) - obtenido > clima_programado.MAX_ANTIGUEDAD:
        return _r(ATRASADA, fecha, zonas, "La recolección programada está atrasada")
    return _r(OK, fecha, zonas, "Recolección programada")


def _cbot():
    datos = ConectorAgro().precios_cbot_chicago()
    n = sum(1 for k in datos if k.endswith("_chicago_usd_tn"))
    estado = OK if n == 3 else PARCIAL if n else SIN_DATOS
    try:
        obtenido = datetime.fromisoformat(mercado_programado.descargar()["obtenido"])
    except (KeyError, TypeError, ValueError):
        return _r(estado, registros=n, detalle="Consulta directa, sin recolección programada")
    fecha = obtenido.astimezone(_HORA_AR).strftime("%d/%m %H:%M")
    if datetime.now(timezone.utc) - obtenido > mercado_programado.MAX_ANTIGUEDAD:
        return _r(ATRASADA if n else SIN_DATOS, fecha, n,
                  "La recolección programada está atrasada")
    return _r(estado, fecha, n, "Recolección programada")


def _dolar():
    valor = ConectorDatos().tipo_cambio_bcra().get("usd_oficial_ars")
    if valor is None:
        return _r(SIN_DATOS)
    return _r(OK, registros=1, detalle="La fuente no informa la fecha del precio")


def _gasoil():
    try:
        _, periodo = consultar_gasoil()
    except Exception as e:
        return _r(SIN_DATOS, detalle=_resumir(str(e)))
    return _r(OK, periodo, 1)


def _matba():
    if not (os.environ.get("MATBA_USER") and os.environ.get("MATBA_PASSWORD")):
        return _r(NO_CONFIGURADA, detalle="Faltan MATBA_USER y MATBA_PASSWORD")
    datos = ConectorAgro().precios_futuros_matba()
    n = sum(1 for k in datos if k.endswith("_rosario_usd_tn"))
    return _r(OK if n == 3 else PARCIAL if n else SIN_DATOS, registros=n)


def _usda():
    if not os.environ.get("USDA_API_KEY"):
        return _r(NO_CONFIGURADA, detalle="Falta USDA_API_KEY")
    datos = ConectorGlobal().oferta_demanda_usda("soja")
    if str(datos.get("fuente", "")).startswith("referencia"):
        return _r(SIN_DATOS)
    return _r(OK, datos.get("campaña"), 1)


def _faostat():
    filas = ConectorGlobal().ranking_productores("soja")
    if not filas or filas[0].get("referencia"):
        return _r(REFERENCIA, registros=len(filas),
                  detalle="Se muestra una tabla fija cargada en el código")
    return _r(OK, str(filas[0].get("año")), len(filas))


def _fija(estado, detalle):
    return lambda: _r(estado, detalle=detalle)


# (nombre, tipo, frecuencia de la fuente, comprobación)
FUENTES = [
    ("Clima — Open-Meteo", "API pública", "cada 20 min (puede atrasarse)", _clima),
    ("Granos Chicago — Yahoo Finance", "API pública", "diaria", _cbot),
    ("Dólar oficial — dolarapi.com", "API pública", "diaria", _dolar),
    ("Gasoil — datos.gob.ar", "API oficial", "mensual", _gasoil),
    ("Granos Rosario — MATBA-ROFEX", "API con credenciales", "diaria", _matba),
    ("Oferta y demanda — USDA", "API con clave", "mensual", _usda),
    ("Productores — FAOSTAT", "API pública", "anual", _faostat),
    ("Retenciones — Decreto 423/2026", "Norma cargada en código", "cuando cambia",
     _fija(REFERENCIA, "Actualizar a mano si cambia la norma")),
    ("Fletes por zona", "Valores fijos", "manual",
     _fija(REFERENCIA, "No puntúan; cargar el flete vigente a mano")),
    ("Camiones, silos e índice de Palmer", "Sin conector", "—",
     _fija(SIN_FUENTE, "Sin fuente automática")),
]


def _evaluar(fuente) -> dict:
    nombre, tipo, frecuencia, comprobar = fuente
    motivos = _Motivos()
    registro = logging.getLogger("argo")
    registro.addHandler(motivos)
    try:
        resultado = comprobar()
    except Exception as e:
        resultado = _r(SIN_DATOS, detalle=_resumir(str(e)))
    finally:
        registro.removeHandler(motivos)
    if resultado["estado"] in (SIN_DATOS, PARCIAL, REFERENCIA) and motivos.mensajes:
        causa = _resumir(motivos.mensajes[0])
        resultado["detalle"] = " · ".join(filter(None, [resultado["detalle"], causa]))
    return {"nombre": nombre, "tipo": tipo, "frecuencia": frecuencia, **resultado}


def evaluar_fuentes() -> dict:
    """{'consultado': 'dd/mm HH:MM', 'fuentes': [...]}, con caché de 10 min."""
    with _lock:
        ahora = datetime.now(timezone.utc)
        if _cache and ahora - _cache["ts"] < _VIGENCIA:
            return _cache["datos"]
        pool = ThreadPoolExecutor(max_workers=len(FUENTES))
        tareas = [pool.submit(_evaluar, f) for f in FUENTES]
        wait(tareas, timeout=_PLAZO)
        fuentes = [
            t.result() if t.done() else
            {"nombre": f[0], "tipo": f[1], "frecuencia": f[2],
             **_r(SIN_DATOS, detalle=f"No respondió en {_PLAZO} s")}
            for t, f in zip(tareas, FUENTES)
        ]
        pool.shutdown(wait=False, cancel_futures=True)
        datos = {"consultado": ahora.astimezone(_HORA_AR).strftime("%d/%m %H:%M"),
                 "fuentes": fuentes}
        _cache.update(ts=ahora, datos=datos)
        return datos
