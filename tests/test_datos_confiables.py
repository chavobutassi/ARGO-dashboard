"""Regresiones: ningún valor inventado llega al score."""
import os, sys
from datetime import date
from unittest import mock
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import numpy as np
import requests

from core.engine import ArgoEngine
from core.risk_scorer import LecturaIndicador, NivelRiesgo
from core.simulador import SimuladorMonteCarlo
from data.connectors import ConectorDatos
from data.connectors_global import ConectorGlobal
from data.retenciones import retenciones_vigentes

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
AGRO = os.path.join(RAIZ, "config", "agro_ejemplo.json")


def caida(*a, **k):
    raise requests.ConnectionError("sin red")


class R:
    status_code = 200
    def __init__(s, p): s._p = p
    def json(s): return s._p
    def raise_for_status(s): pass


# 1. Con todas las fuentes caídas no hay lecturas ni score
with mock.patch("requests.get", side_effect=caida):
    c = ConectorDatos()
    assert c.snapshot_a_lecturas(c.snapshot_completo()) == []
    assert set(ConectorGlobal().precios_globales_cbot()) <= {"timestamp", "fuente"}
s = ArgoEngine(AGRO).analizar([])
assert s.score_global is None and s.nivel_global == NivelRiesgo.SIN_DATOS
assert s.alertas_activas == [] and all(r["score"] is None for r in s.to_dict()["riesgos"])

# 2. Lluvia = 30 días cerrados; mínima = pronóstico; 0 mm y bajo cero se conservan
def clima(url, **k):
    if "open-meteo" not in url:
        caida()
    assert "past_days=30" in url
    return R({"current": {"time": "t", "temperature_2m": 12, "precipitation": 9,
                          "wind_speed_10m": 5, "weather_code": 0, "relative_humidity_2m": 50},
              "daily": {"precipitation_sum": [0] * 30 + [7] * 7,
                        "temperature_2m_min": [10] * 30 + [4, -3, 5, 6, 7, 8, 9]}})

with mock.patch("requests.get", side_effect=clima):
    c = ConectorDatos()
    lect = {l.nombre: l.valor for l in c.snapshot_a_lecturas(c.snapshot_completo())}
assert lect["precipitacion_acumulada_mm"] == 0.0
assert lect["temperatura_minima_c"] == -3.0
assert "precio_gasoil_ars" not in lect and "tipo_cambio" not in lect

# 3. Cobertura parcial: se puntúa lo que tiene datos y se declara lo que falta
s = ArgoEngine(AGRO).analizar([LecturaIndicador(k, v) for k, v in lect.items()]
                              + [LecturaIndicador("precio_soja_usd_tn", 430)])
d = s.to_dict()
assert d["cobertura"] == {"evaluados": 3, "total": 4} and d["score_global"] is not None
sequia = [r for r in d["riesgos"] if r["id"] == "RAGR-001"][0]
assert sequia["faltantes"] == ["indice_sequia_palmer"]

# 4. Monte Carlo conserva el signo
np.random.seed(1)
sim = SimuladorMonteCarlo(AGRO)
p = sim._perturbar_lecturas([LecturaIndicador("indice_sequia_palmer", -2.4),
                             LecturaIndicador("temperatura_minima_c", -3.0),
                             LecturaIndicador("precipitacion_acumulada_mm", 0.0)])
assert p[0].valor < 0 and p[1].valor < 0 and p[2].valor >= 0

# 5. Retenciones por fecha
assert retenciones_vigentes(date(2026, 12, 31)) == {"soja": .24, "maiz": .085, "trigo": .055, "girasol": .045}
assert retenciones_vigentes(date(2027, 1, 1)) == {"soja": .2375, "maiz": .0825, "trigo": .055, "girasol": .0425}
assert retenciones_vigentes(date(2027, 12, 31))["soja"] == .21
assert retenciones_vigentes(date(2028, 12, 31)) == {"soja": .15, "maiz": .055, "trigo": .055, "girasol": .03}

# 7. Clima programado: se usa si es reciente y se descarta si está viejo
from datetime import datetime, timedelta, timezone
from data import clima_programado as CP

def guardado(hace_horas):
    cuerpo = clima("open-meteo past_days=30").json()
    cuando = datetime.now(timezone.utc) - timedelta(hours=hace_horas)
    def get(url, **k):
        if "clima.json" in url:
            return R({"obtenido": cuando.isoformat(), "zonas": {CP.clave(-33.0, -61.0): cuerpo}})
        caida()
    return get

for horas, sirve in ((1, True), (7, False)):
    CP._cache.clear()
    with mock.patch("requests.get", side_effect=guardado(horas)):
        d = ConectorDatos().clima_actual(-33.0, -61.0, "x")
        assert (d.get("temperatura_minima_7d_c") == -3) is sirve, (horas, d)
        if sirve:
            from data.connectors_agro import ConectorAgro
            a = ConectorAgro().clima_agro(-33.0, -61.0, "x")
            assert a["lluvia_acumulada_7d_mm"] == 49      # solo pronóstico, sin los 30 días previos
CP._cache.clear()

# 8. Sin indicadores fuera de umbral ningún riesgo supera BAJO
from core.risk_scorer import ScorerRiesgo, LecturaIndicador, NivelRiesgo
cfg = {"id": "X", "nombre": "x", "categoria": "climatico", "probabilidad_base": 1.0,
       "impacto_base": 1.0, "umbrales": {"lluvia_mm": {"alerta": 50, "critico": 80}}}
calmo = ScorerRiesgo().calcular(cfg, [LecturaIndicador("lluvia_mm", 10)], 0.0)
assert calmo.nivel == NivelRiesgo.BAJO and calmo.score == 0.29, calmo
activo = ScorerRiesgo().calcular(cfg, [LecturaIndicador("lluvia_mm", 90)], 0.0)
assert activo.nivel == NivelRiesgo.CRITICO, activo

# 9. Calidad de datos: con todo caído ninguna fuente externa figura OK
from data import calidad as Q
CP._cache.clear(); Q._cache.clear()
with mock.patch("requests.get", side_effect=caida), mock.patch("requests.post", side_effect=caida):
    informe = Q.evaluar_fuentes()
estados = {f["nombre"]: f["estado"] for f in informe["fuentes"]}
assert "OK" not in estados.values(), estados
assert estados["Clima — Open-Meteo"] == "SIN DATOS"
assert estados["Productores — FAOSTAT"] == "REFERENCIA"
assert not any("http" in f["detalle"] for f in informe["fuentes"]), informe
CP._cache.clear(); Q._cache.clear()

import json
import os
import sys
# 10. Mercado programado y historial
import csv, tempfile
from data import mercado_programado as MP
from data.connectors_agro import ConectorAgro
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
import historial, recolectar_mercado
chart = {"chart": {"result": [{"meta": {"regularMarketPrice": 1100, "regularMarketTime": 1},
                               "indicators": {"quote": [{"close": [1000] * 250}]}}]}}
paquete = {"obtenido": datetime.now(timezone.utc).isoformat(), "fuente": "Yahoo",
           "simbolos": {s: chart for s in MP.SIMBOLOS}}
def solo_mercado(url, **k):
    return R(paquete) if "mercado.json" in url else caida()
MP._cache.clear()
with mock.patch("requests.get", side_effect=solo_mercado):
    d = ConectorAgro().precios_cbot_chicago()
assert d["soja_percentil_12m"] == 100.0, d
MP._cache.clear()
with tempfile.TemporaryDirectory() as tmp:
    ruta = os.path.join(tmp, "mercado.json")
    json.dump(paquete, open(ruta, "w"))
    historial.main(tmp, [ruta]); historial.main(tmp, [ruta, os.path.join(tmp, "no-existe.json")])
    archivo = os.listdir(os.path.join(tmp, "historial"))[0]
    assert len(list(csv.reader(open(os.path.join(tmp, "historial", archivo))))) == 7  # encabezado + 2x3
    # descarga incompleta: no escribe nada
    destino = os.path.join(tmp, "nuevo.json")
    with mock.patch("requests.get", side_effect=caida), mock.patch("time.sleep"):
        try:
            recolectar_mercado.main(destino)
        except Exception:
            pass
    assert not os.path.exists(destino)

# 11. La recomendación de venta no afirma nada sobre factores sin dato
venta = ConectorAgro().score_decision_venta
import inspect
texto = inspect.getsource(venta)
assert "Rosario sin descuento anormal" not in texto

# 12. Con menos de 70 puntos evaluados no se recomienda vender
MP._cache.clear(); CP._cache.clear()
def mercado_y_clima(url, **k):
    if "mercado.json" in url: return R(paquete)
    if "clima.json" in url: caida()
    if "open-meteo" in url: return clima("open-meteo forecast_days=7")
    if "dolarapi" in url: return R({"compra": 1600, "venta": 1660})
    caida()
with mock.patch("requests.get", side_effect=mercado_y_clima):
    ag = ConectorAgro()
    d = ag.score_decision_venta(ag.snapshot_agro(), "soja", "pampa_humeda")
assert d["cobertura_pts"] < 70 and d["recomendacion"] in ("PRELIMINAR", "SIN DATOS"), d
MP._cache.clear()

# 6. La primera visita tras arrancar responde bien (sin ids duplicados)
from dashboard.app import server
assert server.test_client().get("/").status_code == 200

print("OK test_datos_confiables")

# ── Calendario de siembra y cosecha ──────────────────────────
from data import calendario as cal

assert cal.etapa("trigo", 6) == "Siembra"
assert cal.etapa("trigo", 12) == "Cosecha"
assert cal.etapa("soja", 12) == "Siembra"
assert cal.etapa("soja", 2) == "Desarrollo"
assert cal.etapa("girasol", 6) == "Sin labores"
# Con buen clima pero fuera de época, la cosecha no figura como abierta
assert cal.estado_cosecha("soja", 12, True) == "Fuera de época"
assert cal.estado_cosecha("soja", 5, True) == "Abierta"
assert cal.estado_cosecha("soja", 5, False) == "Cerrada"
assert cal.estado_cosecha("soja", 5, None) == "N/D"
for c in cal.CALENDARIO.values():
    meses = c["siembra"] + c["cosecha"] + c["desarrollo"]
    assert len(meses) == len(set(meses)), "un mes no puede tener dos etapas"
print("Calendario: OK")

# ── Margen por hectárea ──────────────────────────────────────
from data.margen import calcular

# 30 qq/ha = 3 tn x 300 = 900; flete 60; comisión 2% = 18; fijos 500
m = calcular(30, 300, 300, 200, 20, 2)
assert (m["ingreso_ha"], m["costo_ha"], m["margen_ha"]) == (900, 578, 322), m
# En el precio y en el rinde de indiferencia el margen es cero
assert abs(calcular(30, m["precio_indiferencia"], 300, 200, 20, 2)["margen_ha"]) < 0.1
assert abs(calcular(m["rinde_indiferencia_qq"], 300, 300, 200, 20, 2)["margen_ha"]) < 1.5      # rinde redondeado a 0,1 qq
# Faltantes, negativos e imposibles no producen números
assert "error" in calcular(None, 300, 300)
assert "error" in calcular(30, 300, -1)
assert "error" in calcular(30, 300, 300, comercial_pct=100)
assert calcular(30, 10, 300, flete_usd_tn=20)["rinde_indiferencia_qq"] is None
assert calcular(30, 300, 300)["no_incluido"] == ["alquiler", "flete", "comercialización"]
print("Margen: OK")

# ── Peso del camión ──────────────────────────────────────────
from data.peso import controlar

assert controlar("S1-D2-D2", 15, None)["carga_maxima_t"] == 27
assert controlar("S1-D2-D2", 15, 27)["estado"] == "DENTRO DEL LÍMITE"
assert controlar("S1-D2-D2", 15, 27.5)["estado"] == "EN TOLERANCIA"
p = controlar("S1-D2-D2", 15, 29)
assert p["estado"] == "EXCEDIDO" and p["exceso_t"] == 2
assert "error" in controlar("S1-D2-D2", None, 10)
assert "error" in controlar("S1-D2-D2", 45, 0)
assert "error" in controlar("otro", 15, 10)
print("Peso: OK")

# ── Datos propios de logística y hora argentina ─────────────
import time as _time
from datetime import datetime as _dt, timezone as _tz
import dashboard.app as dapp

assert _time.timezone == 3 * 3600, "las horas deben mostrarse en UTC-3"
correr = getattr(dapp.correr_analisis, "__wrapped__", dapp.correr_analisis)
def analizar(camiones, silo):
    return correr(None, None, camiones, silo, "agro", "pampa_humeda", "soja", None, None)
with mock.patch("requests.get", side_effect=lambda url, **k: caida()):
    sin = analizar(None, None)[3]
    con = analizar(0, 1500)          # 0 camiones es un dato válido
assert sin["fuentes"]["camiones_disponibles"] == "sin dato"
assert con[3]["n_real"] == sin["n_real"] + 2, (sin["n_real"], con[3]["n_real"])
logistica = [r for r in con[0]["riesgos"] if "logistica" in r["nombre"].lower()]
assert logistica and logistica[0]["nivel"] != "SIN DATOS", con[0]["riesgos"]
assert "camiones_disponibles" not in analizar(-1, None)[0]["lecturas"]
print("Logística y hora: OK")

# ── Comparador de cultivos ──────────────────────────────────
from data.comparador import comparar, proxima_siembra

vals = {"soja": (30, 300, 300, 200, 20, 2), "maiz": (80, 180, 500, 200, 20, 2),
        "trigo": (None, 200, 250, None, None, None)}
rank, faltan = comparar(vals)
assert faltan == ["trigo"] and [r["cultivo"] for r in rank] == ["maiz", "soja"], rank
assert rank[0]["margen_ha"] == calcular(80, 180, 500, 200, 20, 2)["margen_ha"]
bajo, _ = comparar(vals, var_precio_pct=-20)
assert bajo[0]["margen_ha"] == calcular(80, 144, 500, 200, 20, 2)["margen_ha"]
assert comparar(vals, var_rinde_pct=-10)[0][0]["margen_ha"] < rank[0]["margen_ha"]
assert proxima_siembra("soja", 1) == "se siembra ahora"
assert proxima_siembra("trigo", 1) == "se siembra desde mayo"

comp = getattr(dapp.mostrar_comparador, "__wrapped__", dapp.mostrar_comparador)
args = []
for c in dapp._CULTIVOS_MARGEN:
    args += list(vals.get(c, (None,) * 6))
assert "Maíz deja el mayor margen" in str(comp(*args, 0, 0))
assert "al menos dos" in str(comp(*([None] * 24), 0, 0))
print("Comparador: OK")
