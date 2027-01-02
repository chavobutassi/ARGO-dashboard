"""
Argo — Dashboard Visual (Fase 3)
=================================
Paneles incorporados:
  1. KPIs con sparkline de tendencia histórica
  2. Bullet chart vs objetivo  (reemplaza gauge)
  3. Semáforo por categoría de riesgo  (nuevo)
  4. Panel leading vs lagging            (nuevo)
  5. Pareto de impacto acumulado         (nuevo)
  6. Escenarios Monte Carlo              (nuevo)
  7. Matriz probabilidad × impacto       (existente)
  8. SITREP ejecutivo                    (existente)

Corre con:  python dashboard/app.py
Abre:       http://localhost:8050
"""
import os
import json
import sys
import time
from pathlib import Path
from datetime import datetime

# El servidor corre en UTC: las horas en pantalla son las de la Argentina (UTC-3).
os.environ["TZ"] = "<-03>3"
if hasattr(time, "tzset"):          # no existe en Windows
    time.tzset()

import plotly.graph_objects as go
import pandas as pd

import dash
from dash import dcc, html, Input, Output, State
import dash_bootstrap_components as dbc

# ── Resolución de rutas robusta ─────────────────────────────
# Soporta: python dashboard/app.py  |  python app.py  |  módulo anidado
_here = Path(__file__).resolve().parent
_ROOT = _here  # se actualiza al encontrar core/
for _candidate in [_here.parent, _here, _here.parent.parent]:
    if (_candidate / "core").is_dir():
        if str(_candidate) not in sys.path:
            sys.path.insert(0, str(_candidate))
        _ROOT = _candidate   # raíz real del proyecto
        break

def _cfg(relpath: str) -> str:
    """Convierte un path relativo de config en absoluto desde la raíz del proyecto."""
    return str(_ROOT / relpath)

try:
    from core.engine import ArgoEngine
    from core.risk_scorer import LecturaIndicador, NivelRiesgo
except ImportError as e:
    raise ImportError(
        f"\n\nArgo no puede importar el motor central: {e}\n"
        f"Corré desde la raíz del proyecto:  python dashboard/app.py\n"
        f"y verificá que exista  core/engine.py  y  core/risk_scorer.py\n"
    ) from e

from dashboard import acceso, ops
from data.calidad import evaluar_fuentes
from data.margen import calcular as calcular_margen
from data.comparador import comparar as comparar_cultivos, proxima_siembra
from data.peso import CONFIGURACIONES, controlar as controlar_peso
from data.calendario import (CALENDARIO, FUENTE, MESES, URL as URL_CALENDARIO,
                             estado_cosecha, etapa, mes_actual)

try:
    from core.simulador import SimuladorMonteCarlo
    MONTECARLO_DISPONIBLE = True
except ImportError:
    MONTECARLO_DISPONIBLE = False
    print("[Argo] Aviso: simulador.py no encontrado — panel Monte Carlo desactivado.")

try:
    from data.connectors import ConectorDatos
    CONECTORES_DISPONIBLE = True
except (ImportError, SyntaxError) as _e:
    CONECTORES_DISPONIBLE = False
    if isinstance(_e, SyntaxError):
        print("[Argo] Aviso: data/connectors.py tiene un problema de encoding.")
        print("       Reemplazalo con el archivo limpio generado por Argo.")
    else:
        print("[Argo] Aviso: connectors.py no encontrado en data/ — sin datos en vivo.")

try:
    from data.connectors_agro import ConectorAgro, ZONAS_AGRO
    _conector_agro: "ConectorAgro | None" = ConectorAgro()
    AGRO_DISPONIBLE = True
except (ImportError, Exception) as _e:
    AGRO_DISPONIBLE = False
    _conector_agro = None
    print(f"[Argo] Aviso: connectors_agro.py no disponible — panel agro desactivado. ({_e})")

try:
    from data.connectors_global import ConectorGlobal
    _conector_global: "ConectorGlobal | None" = ConectorGlobal()
    GLOBAL_DISPONIBLE = True
except (ImportError, Exception) as _e:
    GLOBAL_DISPONIBLE = False
    _conector_global = None
    print(f"[Argo] Aviso: connectors_global.py no disponible — panel global desactivado. ({_e})")


# ── Paleta Argo ────────────────────────────────────────────
COLORES = {
    # ── Niveles de riesgo — vivos y con contraste ────────────
    "CRITICO":       "#FF5F5E",
    "ALTO":          "#FF7040",
    "MEDIO":         "#F0A030",
    "BAJO":          "#7EC832",
    "SIN_DATOS":     "#8A9CB4",

    # ── Fondos de riesgo ─────────────────────────────────────
    "fondo_critico": "rgba(255, 95, 94, 0.12)",
    "fondo_alto":    "rgba(255, 112, 64, 0.12)",
    "fondo_medio":   "rgba(240, 160, 48, 0.10)",
    "fondo_bajo":    "rgba(126, 200, 50, 0.10)",

    "fondo_sin_datos": "rgba(138, 156, 180, 0.10)",

    # ── Bordes de riesgo ─────────────────────────────────────
    "borde_critico": "rgba(255, 95, 94, 0.40)",
    "borde_alto":    "rgba(255, 112, 64, 0.40)",
    "borde_medio":   "rgba(240, 160, 48, 0.35)",
    "borde_bajo":    "rgba(126, 200, 50, 0.35)",

    # ── Superficies ──────────────────────────────────────────
    "fondo":         "transparent",
    "card":          "rgba(16, 28, 48, 0.95)",
    "borde":         "rgba(255, 255, 255, 0.09)",

    # ── Tipografía — máximo contraste ────────────────────────
    "texto":         "#F0EEE8",
    "texto2":        "#8A9CB4",

    # ── Acento ───────────────────────────────────────────────
    "azul":          "#4DA3F0",
}

import logging
log = logging.getLogger("Argo.dashboard")

NIVEL_ORDEN = {"CRITICO": 4, "ALTO": 3, "MEDIO": 2, "BAJO": 1, "SIN_DATOS": 0}

# Coordenadas geográficas de cada empresa y su provincia
EMPRESA_COORDS = {
    "Transportadora del Sur S.A.":       (-38.72, -62.27, "Buenos Aires"),
    "Cooperativa Agropecuaria Pampa Sur": (-32.95, -60.64, "Santa Fe"),
    "YPF Vaca Muerta":                   (-38.95, -68.06, "Neuquén"),
    "Andreani Logística S.A.":           (-34.62, -58.38, "Buenos Aires"),
    "ACA Agropecuaria Coop. Ltda.":      (-32.95, -60.64, "Santa Fe"),
    "Pan American Energy S.A.":          (-38.65, -69.20, "Neuquén"),
    "Livent Argentina S.A. (Fenix)":     (-23.63, -67.49, "Jujuy"),
    "Coto CICSA":                        (-34.55, -58.45, "Buenos Aires"),
    "Swiss Medical S.A.":                (-34.60, -58.50, "Buenos Aires"),
}

# Riesgo base por provincia (agregado de todas las empresas conocidas)
PROV_RIESGO_BASE = {
    "Buenos Aires": ("MEDIO", 41),
    "Ciudad Autónoma de Buenos Aires": ("MEDIO", 41),
    "Santa Fe":     ("MEDIO", 58),
    "Neuquén":      ("ALTO",  61),
    "Jujuy":        ("ALTO",  65),
}

# Cache del GeoJSON de provincias (se carga una vez al inicio)
_GEOJSON_CACHE: dict = {}

def _cargar_geojson_provincias() -> dict:
    global _GEOJSON_CACHE
    if _GEOJSON_CACHE:
        return _GEOJSON_CACHE
    try:
        import requests as _req
        r = _req.get(
            "https://apis.datos.gob.ar/georef/api/provincias?formato=geojson&max=30",
            timeout=8
        )
        _GEOJSON_CACHE = r.json()
        log.info(f"GeoJSON provincias cargado: {len(_GEOJSON_CACHE.get('features', []))} provincias")
    except Exception as e:
        log.warning(f"GeoJSON provincias no disponible ({e}) — mapa en modo scatter")
        _GEOJSON_CACHE = {}
    return _GEOJSON_CACHE

# Instancia global del conector (con cache de 30 min)
_conector: "ConectorDatos | None" = ConectorDatos() if CONECTORES_DISPONIBLE else None


def _evaluados(data: dict) -> list[dict]:
    """Riesgos con score (excluye los que no tienen datos)."""
    return [r for r in data["riesgos"] if r["score"] is not None]


def _origen_lecturas(config: dict, lecturas: list) -> dict[str, str]:
    """{indicador monitoreado: "en vivo" | "sin dato"} según las lecturas."""
    con_dato = {l.nombre for l in lecturas}
    return {
        ind: ("en vivo" if ind in con_dato else "sin dato")
        for r in config.get("riesgos", [])
        for ind in r.get("indicadores", [])
    }


# ── Helpers de estilo ───────────────────────────────────────
def _card(extra: dict | None = None) -> dict:
    base = {
        "backgroundColor": COLORES["card"],
        "border":          f"1px solid {COLORES['borde']}",
        "borderTop":       "1px solid rgba(255,255,255,0.13)",
        "borderRadius":    "12px",
        "padding":         "16px 18px",
        "boxShadow":       "0 1px 0 rgba(255,255,255,0.06) inset, 0 8px 32px rgba(0,0,0,0.4)",
    }
    if extra:
        base.update(extra)
    return base

def _lbl(texto: str) -> html.Div:
    return html.Div(texto, style={
        "fontSize": "10px", "color": COLORES["texto2"], "fontWeight": "700",
        "textTransform": "uppercase", "letterSpacing": "0.08em", "marginBottom": "10px",
    })


# ── Almacén de valores manuales (Supabase si está configurado) ──
try:
    from data.almacen_manual import AlmacenManual
    _almacen = AlmacenManual()
except Exception:                      # pragma: no cover
    _almacen = None
ALMACEN_ACTIVO = bool(_almacen and _almacen.disponible)

# (id del campo en el layout, clave del valor manual)
CAMPOS_MANUALES = [
    ("man-soja",       "soja_rosario_usd_tn"),
    ("man-maiz",       "maiz_rosario_usd_tn"),
    ("man-trigo",      "trigo_rosario_usd_tn"),
    ("man-tc",         "usd_oficial_ars"),
    ("man-gasoil",     "gasoil_ars_litro"),
    ("man-lluvia",     "lluvia_acumulada_7d_mm"),
    ("man-flete",      "flete_ars_tn"),
    ("man-ret-soja",   "ret_soja_pct"),
    ("man-ret-maiz",   "ret_maiz_pct"),
    ("man-ret-trigo",  "ret_trigo_pct"),
    ("man-ret-girasol", "ret_girasol_pct"),
]


# ── Datos propios de logística (no hay fuente automática) ───
def _panel_logistica() -> html.Div:
    def _campo(id_, etiqueta):
        return html.Div(children=[
            html.Div(etiqueta, style={"fontSize": "10px", "color": COLORES["texto2"],
                                      "marginBottom": "4px"}),
            # Solo duran la pestaña abierta: un dato viejo no debe figurar como actual
            dcc.Input(
                id=id_, type="number", min=0, step="any", debounce=True,
                placeholder="sin dato", persistence=True, persistence_type="session",
                style={"width": "100%", "fontSize": "12px", "padding": "6px 8px",
                       "borderRadius": "6px", "boxSizing": "border-box",
                       "border": f"1px solid {COLORES['borde']}",
                       "backgroundColor": COLORES["fondo"], "color": COLORES["texto"]},
            ),
        ])

    return html.Div(id="sec-logistica", style=_card(), children=[
        _lbl("Tus datos de logística"),
        html.Div(style={"display": "grid", "gap": "8px",
                        "gridTemplateColumns": "repeat(auto-fill, minmax(140px, 1fr))"},
                 children=[_campo("log-camiones", "Camiones disponibles"),
                           _campo("log-silo", "Capacidad libre en silo (t)")]),
        html.Div("Cargalos con el dato de hoy; se borran al cerrar la pestaña. "
                 "Los camiones definen la alerta de logística (menos de 5) y la "
                 "crítica (menos de 2). El silo todavía no tiene nivel de alerta.",
                 style={"fontSize": "10px", "color": COLORES["texto2"], "marginTop": "8px"}),
    ])


# ── Control de peso del camión ──────────────────────────────
def _panel_peso() -> html.Div:
    def _campo(id_, etiqueta, ayuda):
        return html.Div(children=[
            html.Div(etiqueta, style={"fontSize": "10px", "color": COLORES["texto2"],
                                      "marginBottom": "4px"}),
            dcc.Input(
                id=id_, type="number", min=0, step="any", debounce=True,
                placeholder=ayuda, persistence=True, persistence_type="local",
                style={"width": "100%", "fontSize": "12px", "padding": "6px 8px",
                       "borderRadius": "6px", "boxSizing": "border-box",
                       "border": f"1px solid {COLORES['borde']}",
                       "backgroundColor": COLORES["fondo"], "color": COLORES["texto"]},
            ),
        ])

    return html.Div(id="sec-peso", style=_card(), children=[
        _lbl("Control de peso del camión"),
        dcc.Dropdown(
            id="peso-config", clearable=False, searchable=False, value="S1-D2-D2",
            persistence=True, persistence_type="local",
            options=[{"label": n, "value": k} for k, (n, _) in CONFIGURACIONES.items()],
            style={"fontSize": "12px", "marginBottom": "8px"},
        ),
        html.Div(style={"display": "grid", "gap": "8px",
                        "gridTemplateColumns": "repeat(auto-fill, minmax(140px, 1fr))"},
                 children=[_campo("peso-tara", "Tara, camión vacío (t)", "ej. 15"),
                           _campo("peso-carga", "Carga (t)", "opcional")]),
        html.Div(id="peso-resultado", style={"marginTop": "12px"}),
        html.Div("Solo controla el peso total. También se pesa cada eje, y puentes o "
                 "rutas provinciales pueden tener límites menores. Fuente: Decreto "
                 "689/2026.",
                 style={"fontSize": "10px", "color": COLORES["texto2"], "marginTop": "8px"}),
    ])


# ── Margen por hectárea (datos del usuario, guardados en su navegador) ──
_CULTIVOS_MARGEN = ("soja", "maiz", "trigo", "girasol")
_CAMPOS_MARGEN = [
    ("rinde",    "Rinde",                 "qq/ha",    "obligatorio"),
    ("precio",   "Precio neto",           "USD/tn",  "obligatorio"),
    ("directos", "Costos directos",       "USD/ha",   "obligatorio"),
    ("alquiler", "Alquiler",              "USD/ha",   "opcional"),
    ("flete",    "Flete",                 "USD/tn",   "opcional"),
    ("comercial", "Comercialización",     "% ingreso", "opcional"),
]


_NOMBRES_CULTIVO = {"soja": "Soja", "maiz": "Maíz", "trigo": "Trigo", "girasol": "Girasol"}


def _panel_margen() -> html.Div:
    """Un juego de campos por cultivo, para no mezclar costos entre cultivos."""
    def _campo(cultivo, clave, etiqueta, unidad, ayuda):
        return html.Div(children=[
            html.Div(f"{etiqueta} ({unidad})", style={
                "fontSize": "10px", "color": COLORES["texto2"], "marginBottom": "4px"}),
            dcc.Input(
                id=f"margen-{cultivo}-{clave}", type="number", min=0, step="any",
                debounce=True, placeholder=ayuda,
                persistence=True, persistence_type="local",
                style={"width": "100%", "fontSize": "12px", "padding": "6px 8px",
                       "borderRadius": "6px", "boxSizing": "border-box",
                       "border": f"1px solid {COLORES['borde']}",
                       "backgroundColor": COLORES["fondo"], "color": COLORES["texto"]},
            ),
        ])

    bloques = []
    for cultivo in _CULTIVOS_MARGEN:
        bloques.append(html.Div(id=f"margen-bloque-{cultivo}", children=[
            html.Div(style={"display": "grid", "gap": "8px",
                            "gridTemplateColumns": "repeat(auto-fill, minmax(140px, 1fr))"},
                     children=[_campo(cultivo, *c) for c in _CAMPOS_MARGEN]),
            html.Div(id=f"margen-resultado-{cultivo}", style={"marginTop": "12px"}),
        ]))
    return html.Div(id="sec-margen", style=_card(), children=[
        html.Div(id="margen-titulo"),
        html.Div("Calculá con tus números. Se guardan solo en este navegador. "
                 "La pizarra local ya descuenta las retenciones: no las restes otra vez.",
                 style={"fontSize": "10px", "color": COLORES["texto2"],
                        "marginBottom": "10px"}),
        *bloques,
    ])


def _panel_comparador() -> html.Div:
    """Los cuatro cultivos lado a lado, con los números del margen por hectárea."""
    def _escenario(id_, titulo):
        return html.Div(children=[
            html.Div(titulo, style={"fontSize": "10px", "color": COLORES["texto2"],
                                    "marginBottom": "4px"}),
            dcc.RadioItems(
                id=id_, value=0, inline=True,
                options=[{"label": t, "value": v} for t, v in
                         (("-20 %", -20), ("-10 %", -10), ("Hoy", 0), ("+10 %", 10))],
                labelStyle={"fontSize": "12px", "color": COLORES["texto"],
                            "marginRight": "12px", "whiteSpace": "nowrap"},
                inputStyle={"marginRight": "4px"},
            ),
        ])

    return html.Div(id="sec-comparador", style=_card(), children=[
        _lbl("¿Qué me conviene sembrar?"),
        html.Div("Compara los cultivos que completaste en el margen por hectárea. "
                 "Probá qué pasa si cambia el precio o el rinde.",
                 style={"fontSize": "10px", "color": COLORES["texto2"],
                        "marginBottom": "10px"}),
        html.Div(style={"display": "flex", "gap": "16px", "flexWrap": "wrap",
                        "marginBottom": "10px"}, children=[
            _escenario("comp-precio", "Precio"),
            _escenario("comp-rinde", "Rinde"),
        ]),
        html.Div(id="comp-resultado"),
        # Elegir el cultivo a completar sin volver al encabezado
        html.Div(style={"display": "flex", "gap": "6px", "flexWrap": "wrap",
                        "alignItems": "center", "marginTop": "10px"}, children=[
            html.Span("Cargar datos:", style={"fontSize": "11px", "color": COLORES["texto2"]}),
            *[html.A(_NOMBRES_CULTIVO[c], id=f"comp-cargar-{c}", href="#sec-margen",
                     n_clicks=0, style={
                         "fontSize": "12px", "textDecoration": "none",
                         "color": COLORES["texto"], "borderRadius": "16px",
                         "border": f"1px solid {COLORES['borde']}", "padding": "6px 12px"})
              for c in _CULTIVOS_MARGEN],
        ]),
    ])


# ── Valores manuales del panel agro (opcionales, persisten en el navegador) ──
def _panel_valores_manuales() -> html.Details:
    """
    Campos editables que reemplazan a la fuente automática cuando se completan.
    Vacío = se usa el dato en vivo. Se guardan en el navegador (localStorage).
    """
    def _campo(id_, etiqueta, unidad, paso):
        return html.Div(style={"flex": "1", "minWidth": "130px"}, children=[
            html.Div(f"{etiqueta} ({unidad})", style={
                "fontSize": "10px", "color": COLORES["texto2"], "marginBottom": "4px",
            }),
            dcc.Input(
                id=id_, type="number", min=0, step=paso, debounce=True,
                placeholder="auto",
                # Con almacén en servidor los valores vienen de Supabase;
                # si no, se recuerdan en el navegador.
                **({} if ALMACEN_ACTIVO else
                   {"persistence": True, "persistence_type": "local"}),
                style={"width": "100%", "fontSize": "12px", "padding": "6px 8px",
                       "borderRadius": "6px", "boxSizing": "border-box",
                       "border": f"1px solid {COLORES['borde']}",
                       "backgroundColor": COLORES["fondo"], "color": COLORES["texto"]},
            ),
        ])

    return html.Details(style={"marginTop": "14px"}, children=[
        html.Summary("Valores manuales (opcional)", style={
            "fontSize": "11px", "color": COLORES["texto2"], "cursor": "pointer",
        }),
        html.Div("Si completás un campo, reemplaza al dato automático. "
                 "Dejalo vacío para usar la fuente en vivo."
                 + (" Se guardan en el servidor y se comparten entre dispositivos."
                    if ALMACEN_ACTIVO else " Se guardan solo en este navegador."),
                 style={"fontSize": "10px", "color": COLORES["texto2"], "margin": "8px 0"}),
        html.Div(id="man-estado", style={
            "fontSize": "10px", "color": COLORES["texto2"], "minHeight": "12px",
            "marginBottom": "6px"}),
        html.Div(style={"display": "flex", "gap": "10px", "flexWrap": "wrap"}, children=[
            _campo("man-soja",   "Soja Rosario",  "USD/tn", 1),
            _campo("man-maiz",   "Maíz Rosario",  "USD/tn", 1),
            _campo("man-trigo",  "Trigo Rosario", "USD/tn", 1),
            _campo("man-tc",     "Dólar oficial", "ARS/USD", 1),
            _campo("man-gasoil", "Gasoil",        "ARS/L", 1),
            _campo("man-flete",  "Flete a puerto", "ARS/tn", 100),
            _campo("man-lluvia", "Lluvia 7d",     "mm", 0.1),
        ]),
        html.Div("Retenciones (vacío = cronograma del Decreto 423/2026 según la fecha)",
                 style={
            "fontSize": "10px", "color": COLORES["texto2"], "margin": "12px 0 8px",
        }),
        html.Div(style={"display": "flex", "gap": "10px", "flexWrap": "wrap"}, children=[
            _campo("man-ret-soja",    "Retención soja",    "%", 0.5),
            _campo("man-ret-maiz",    "Retención maíz",    "%", 0.5),
            _campo("man-ret-trigo",   "Retención trigo",   "%", 0.5),
            _campo("man-ret-girasol", "Retención girasol", "%", 0.5),
        ]),
    ])


# ── Empresas + config pre-cargado ───────────────────────────
EMPRESAS: dict = {
    # ── Logística ───────────────────────────────────────
    "transportadora": {
        "label": "Transportadora del Sur S.A.",
        "config": _cfg("config/transportadora_ejemplo.json"),
        "color": "#378ADD",
        "lat": -38.72, "lon": -62.27, "lugar": "Bahía Blanca",
    },
    "agro": {
        "label": "Cooperativa Agropecuaria Pampa Sur",
        "config": _cfg("config/agro_ejemplo.json"),
        "color": "#639922",
        "lat": -37.32, "lon": -63.24, "lugar": "Santa Rosa, La Pampa",
    },
    "ypf": {
        "label": "YPF Vaca Muerta",
        "config": _cfg("config/ypf_vaca_muerta.json"),
        "color": "#E24B4A",
        "lat": -38.95, "lon": -68.07, "lugar": "Neuquén, Vaca Muerta",
    },
    # ── Energía ─────────────────────────────────────────
    "pan_american": {
        "label": "Pan American Energy S.A.",
        "config": _cfg("config/pan_american.json"),
        "color": "#D85A30",
        "lat": -38.9516, "lon": -68.0591, "lugar": "Neuquén, Vaca Muerta",
    },
    # ── Logística ───────────────────────────────────────
    "andreani": {
        "label": "Andreani Logística S.A.",
        "config": _cfg("config/andreani.json"),
        "color": "#378ADD",
        "lat": -34.6037, "lon": -58.3816, "lugar": "Buenos Aires (GBA)",
    },
    # ── Agro ────────────────────────────────────────────
    "aca_agro": {
        "label": "ACA Agropecuaria Coop. Ltda.",
        "config": _cfg("config/aca_agro.json"),
        "color": "#639922",
        "lat": -32.9468, "lon": -60.6393, "lugar": "Rosario, Santa Fe",
    },
    # ── Minería ─────────────────────────────────────────
    "livent": {
        "label": "Livent Argentina S.A. (Fenix)",
        "config": _cfg("config/livent.json"),
        "color": "#534AB7",
        "lat": -23.6345, "lon": -67.4891, "lugar": "Puna Atacameña, Jujuy",
    },
    # ── Retail ──────────────────────────────────────────
    "coto": {
        "label": "Coto CICSA",
        "config": _cfg("config/coto.json"),
        "color": "#1D9E75",
        "lat": -34.6037, "lon": -58.3816, "lugar": "Buenos Aires (GBA)",
    },
    # ── Salud ───────────────────────────────────────────
    "swiss_medical": {
        "label": "Swiss Medical S.A.",
        "config": _cfg("config/swiss_medical.json"),
        "color": "#D4537E",
        "lat": -34.5875, "lon": -58.3974, "lugar": "Buenos Aires (CABA)",
    },
}

# ── Solo empresas agro en el selector ───────────────────────
EMPRESAS_AGRO_IDS = {"agro", "aca_agro"}

# Pre-cargar configs para acceso rápido en callbacks
for _key, _emp in EMPRESAS.items():
    try:
        with open(_emp["config"], encoding="utf-8") as _f:
            _emp["config_data"] = json.load(_f)
    except Exception:
        _emp["config_data"] = {}

# ── Zonas agrícolas de Argentina para el mapa ────────────────
ZONAS_AGRO_MAPA = [
    {"nombre": "Pampa Húmeda Norte",  "lat": -33.0, "lon": -61.0,
     "cultivo": "Soja",  "aptitud": "Alta",  "flete_ars_tn": 14000, "color": "#639922", "size": 22},
    {"nombre": "Pampa Húmeda Centro", "lat": -35.0, "lon": -62.0,
     "cultivo": "Soja/Maíz", "aptitud": "Alta", "flete_ars_tn": 16000, "color": "#639922", "size": 22},
    {"nombre": "Santa Fe Centro",     "lat": -31.5, "lon": -61.5,
     "cultivo": "Soja",  "aptitud": "Alta",  "flete_ars_tn": 12000, "color": "#639922", "size": 20},
    {"nombre": "Entre Ríos",          "lat": -32.0, "lon": -58.5,
     "cultivo": "Soja/Trigo", "aptitud": "Alta", "flete_ars_tn": 18000, "color": "#639922", "size": 18},
    {"nombre": "Córdoba Sur",         "lat": -33.5, "lon": -63.5,
     "cultivo": "Soja",  "aptitud": "Alta",  "flete_ars_tn": 20000, "color": "#639922", "size": 20},
    {"nombre": "Córdoba Norte",       "lat": -30.5, "lon": -63.5,
     "cultivo": "Maíz",  "aptitud": "Media", "flete_ars_tn": 24000, "color": "#BA7517", "size": 16},
    {"nombre": "Buenos Aires Norte",  "lat": -35.0, "lon": -60.0,
     "cultivo": "Trigo/Soja", "aptitud": "Alta", "flete_ars_tn": 15000, "color": "#639922", "size": 18},
    {"nombre": "Buenos Aires Sur",    "lat": -38.0, "lon": -60.5,
     "cultivo": "Trigo/Girasol", "aptitud": "Media", "flete_ars_tn": 22000, "color": "#BA7517", "size": 16},
    {"nombre": "La Pampa Este",       "lat": -36.5, "lon": -64.5,
     "cultivo": "Trigo",  "aptitud": "Media", "flete_ars_tn": 26000, "color": "#BA7517", "size": 14},
    {"nombre": "La Pampa Oeste",      "lat": -37.5, "lon": -67.0,
     "cultivo": "Ganadería", "aptitud": "Baja", "flete_ars_tn": 32000, "color": "#D85A30", "size": 12},
    {"nombre": "Chaco",               "lat": -27.0, "lon": -61.0,
     "cultivo": "Soja",  "aptitud": "Media", "flete_ars_tn": 34000, "color": "#BA7517", "size": 14},
    {"nombre": "Santiago del Estero", "lat": -28.0, "lon": -63.5,
     "cultivo": "Soja",  "aptitud": "Media", "flete_ars_tn": 30000, "color": "#BA7517", "size": 14},
    {"nombre": "Tucumán",             "lat": -27.0, "lon": -65.5,
     "cultivo": "Soja/Caña", "aptitud": "Media", "flete_ars_tn": 32000, "color": "#BA7517", "size": 13},
    {"nombre": "Puerto Rosario ⚓",   "lat": -32.95, "lon": -60.64,
     "cultivo": "Destino exportación", "aptitud": "—", "flete_ars_tn": 0,
     "color": "#378ADD", "size": 18},
]


# ── Métricas bullet por sector ──────────────────────────────
def _metricas_bullet(empresa_id: str, lecturas_dict: dict) -> list[dict]:
    """
    Retorna [{nombre, valor, objetivo}] según el sector.
    valor y objetivo en escala 0-100.
    """
    cfg = EMPRESAS[empresa_id].get("config_data", {})
    sector = cfg.get("empresa", {}).get("sector", "")
    cap = cfg.get("unidad_operacional", {})
    obj = cap.get("umbral_critico", 0.85) * 100   # ej: 0.85 → 85

    # Cada métrica aparece solo si existen sus lecturas: nada se completa.
    v = lecturas_dict.get
    metricas = []

    def _agregar(nombre, valor, objetivo=obj):
        metricas.append({"nombre": nombre, "valor": round(valor, 1), "objetivo": objetivo})

    if sector == "logistica":
        cap_total = max(cap.get("capacidad_total", 14), 1)
        conductores = v("conductores_disponibles")
        if v("vehiculos_en_taller") is not None:
            _agregar("Flota operativa", (cap_total - v("vehiculos_en_taller")) / cap_total * 100)
        if conductores is not None:
            _agregar("Conductores disponibles", conductores / cap_total * 100)
            if v("conductores_sin_reemplazo") is not None:
                _agregar("Cobertura de reemplazos",
                         max(0, 1 - v("conductores_sin_reemplazo") / max(conductores, 1)) * 100)

    elif sector == "agro":
        if v("camiones_disponibles") is not None:
            _agregar("Logística de cosecha", min(100, v("camiones_disponibles") / 8 * 100))
        if v("capacidad_silo_libre_tn") is not None:
            _agregar("Capacidad silo libre",
                     min(100, v("capacidad_silo_libre_tn") / 2000 * 100), 80.0)
        if v("precipitacion_acumulada_mm") is not None:
            _agregar("Índice hídrico (30 días)",
                     min(100, v("precipitacion_acumulada_mm") / 30 * 100))

    elif sector == "energia":
        cap_total = max(cap.get("capacidad_total", 48), 1)
        if v("equipos_produccion_fuera_servicio") is not None:
            _agregar("Disponibilidad equipos",
                     (cap_total - v("equipos_produccion_fuera_servicio")) / cap_total * 100)
        if v("ausentismo_pct") is not None:
            _agregar("Presencia de personal", max(0, 100 - v("ausentismo_pct") * 5))

    return metricas


# ── Leading / Lagging desde sitrep + config ─────────────────
def _leading_lagging(sitrep_data: dict, empresa_id: str) -> tuple[list, list]:
    """
    Leading: indicadores monitoreados que NO dispararon alerta.
    Lagging: indicadores que ya cruzaron su umbral.
    """
    cfg = EMPRESAS[empresa_id].get("config_data", {})
    riesgos_cfg = cfg.get("riesgos", [])

    # Índice de indicadores disparados desde el sitrep
    disparados: set[str] = set()
    lagging: list[dict] = []

    for r in sitrep_data.get("riesgos", []):
        for ind_str in r.get("indicadores", []):
            nombre_ind = ind_str.split("=")[0]
            estado = "CRÍTICO" if "[CRÍTICO]" in ind_str else "ALERTA"
            if nombre_ind not in disparados:
                disparados.add(nombre_ind)
                lagging.append({
                    "nombre": nombre_ind.replace("_", " ").capitalize(),
                    "estado": estado,
                    "riesgo": r["nombre"],
                    "color": COLORES["CRITICO"] if estado == "CRÍTICO" else COLORES["ALTO"],
                })

    # Indicadores monitoreados que no dispararon → leading
    monitoreados: set[str] = set()
    leading: list[dict] = []

    for r_cfg in riesgos_cfg:
        for ind_nombre in r_cfg.get("indicadores", []):
            if ind_nombre not in disparados and ind_nombre not in monitoreados:
                monitoreados.add(ind_nombre)
                hay_dato = sitrep_data.get("fuentes", {}).get(ind_nombre) != "sin dato"
                leading.append({
                    "nombre": ind_nombre.replace("_", " ").capitalize(),
                    "estado": "OK" if hay_dato else "SIN DATO",
                    "riesgo": r_cfg["nombre"],
                    "color": COLORES["BAJO"] if hay_dato else COLORES["SIN_DATOS"],
                })

    return leading, lagging


# ── Figura: Bullet chart ────────────────────────────────────
def _fig_bullet(metricas: list[dict]) -> go.Figure:
    if not metricas:
        return go.Figure()

    fig = go.Figure()
    nombres = [m["nombre"] for m in metricas]
    n = len(metricas)

    for i, m in enumerate(metricas):
        v   = m["valor"]
        obj = m["objetivo"]
        zona_media = obj * 0.75   # límite zona roja / amarilla

        # Zonas de fondo
        for x0, x1, color in [
            (0,          zona_media, COLORES["fondo_critico"]),
            (zona_media, obj,        COLORES["fondo_medio"]),
            (obj,        100,        COLORES["fondo_bajo"]),
        ]:
            fig.add_shape(type="rect",
                          x0=x0, x1=x1, y0=i - 0.35, y1=i + 0.35,
                          fillcolor=color, line_width=0, layer="below")

        # Color de la barra según posición vs objetivo
        if v >= obj:
            c_barra = COLORES["BAJO"]
        elif v >= zona_media:
            c_barra = COLORES["MEDIO"]
        else:
            c_barra = COLORES["ALTO"]

        fig.add_trace(go.Bar(
            x=[v], y=[m["nombre"]],
            orientation="h",
            marker_color=c_barra,
            marker_line_width=0,
            width=0.45,
            showlegend=False,
            hovertemplate=(
                f"<b>{m['nombre']}</b><br>"
                f"Actual: {v:.1f}%<br>"
                f"Objetivo: {obj:.1f}%<extra></extra>"
            ),
        ))

        # Línea de objetivo
        fig.add_shape(type="line",
                      x0=obj, x1=obj, y0=i - 0.48, y1=i + 0.48,
                      line=dict(color=COLORES["texto"], width=2))

        # Etiqueta de valor
        fig.add_annotation(
            x=v + 1.5, y=m["nombre"],
            text=f"<b>{v:.0f}%</b>",
            showarrow=False,
            font=dict(size=11, color=c_barra),
            xanchor="left",
        )

    fig.update_layout(
        margin=dict(l=180, r=60, t=4, b=4),
        height=max(120, n * 80),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        barmode="relative",
        xaxis=dict(range=[0, 110], showgrid=True, gridcolor=COLORES["borde"],
                   gridwidth=0.5, ticksuffix="%", tickfont={"size": 10},
                   showline=False),
        yaxis=dict(showgrid=False, tickfont={"size": 12},
                   categoryorder="array", categoryarray=nombres),
        font={"family": "system-ui"},
    )
    return fig


# ── Figura: Sparkline ───────────────────────────────────────
def _fig_spark(scores: list, color: str) -> go.Figure:
    fig = go.Figure()
    if len(scores) < 2:
        return fig
    xs = list(range(len(scores)))
    fig.add_trace(go.Scatter(
        x=xs, y=[s * 100 for s in scores],
        mode="lines",
        line=dict(color=color, width=1.8, shape="spline"),
        showlegend=False,
        hoverinfo="skip",
    ))
    fig.add_trace(go.Scatter(
        x=[xs[-1]], y=[scores[-1] * 100],
        mode="markers",
        marker=dict(color=color, size=5),
        showlegend=False,
        hoverinfo="skip",
    ))
    fig.update_layout(
        margin=dict(l=0, r=0, t=0, b=0),
        height=36,
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        xaxis=dict(visible=False),
        yaxis=dict(visible=False, range=[0, 100]),
    )
    return fig


# ── Campañas agrícolas (dinámicas: cambian solas cada año) ──
def _campanias(n: int = 3):
    """La campaña gruesa/fina empieza hacia mitad de año: de julio en adelante
    la vigente es año/año+1; antes de julio, año-1/año."""
    hoy = datetime.now()
    inicio = hoy.year if hoy.month >= 7 else hoy.year - 1
    return [(f"{a}_{str(a + 1)[2:]}", f"{a}/{str(a + 1)[2:]}")
            for a in range(inicio, inicio - n, -1)]


CAMPANIAS = _campanias()
CAMPANIA_ACTUAL = CAMPANIAS[0][0]
CAMPANIA_LABELS = {valor: etiqueta for valor, etiqueta in CAMPANIAS}


# ── App ─────────────────────────────────────────────────────
app = dash.Dash(
    __name__,
    assets_folder=str(Path(__file__).parent / "assets"),
    external_stylesheets=[dbc.themes.BOOTSTRAP],
    title="Argo Estrategias Analiticas — Inteligencia Operacional",
    suppress_callback_exceptions=True,
    meta_tags=[{"name": "viewport", "content": "width=device-width, initial-scale=1.0"}],
)
server = app.server

# ── Layout ──────────────────────────────────────────────────
app.layout = html.Div(
    style={"backgroundColor": COLORES["fondo"], "minHeight": "100vh",
           "fontFamily": "system-ui, sans-serif"},
    children=[

        # ── Header ──────────────────────────────────────────
        html.Div(className="argo-header", 
            style={
                "backgroundColor": COLORES["card"],
                "borderBottom": f"1px solid {COLORES['borde']}",
                "padding": "14px 28px",
                "display": "flex",
                "alignItems": "center",
                "justifyContent": "space-between",
            },
            children=[
                html.Div(
                    style={"display": "flex", "alignItems": "center", "gap": "14px"},
                    children=[
                        html.Img(
                            src="/assets/ARGO_img.png",
                            style={
                                "height": "42px",
                                "width": "auto",
                                "objectFit": "contain",
                            },
                        ),
                        html.Div(
                            style={
                                "borderLeft": f"1px solid {COLORES['borde']}",
                                "paddingLeft": "14px",
                                "display": "flex",
                                "flexDirection": "column",
                                "justifyContent": "center",
                            },
                            children=[
                                html.Div("Inteligencia Operacional", style={
                                    "fontSize": "12px", "fontWeight": "500",
                                    "color": COLORES["texto"],
                                    "letterSpacing": "0.02em",
                                }),
                                html.Div("motor de análisis operacional", style={
                                    "fontSize": "10px",
                                    "color": COLORES["texto2"],
                                }),
                            ],
                        ),
                    ],
                ),
                html.Div(className="argo-controles", 
                    style={"display": "flex", "alignItems": "center", "gap": "10px",
                           "flexWrap": "wrap"},
                    children=[

                        # Zona agroclimática
                        dcc.Dropdown(
                            id="zona-selector", searchable=False,
                            options=[
                                {"label": "Pampa Húmeda",         "value": "pampa_humeda"},
                                {"label": "Córdoba Sur",           "value": "cordoba_sur"},
                                {"label": "Santa Fe Centro",       "value": "santa_fe_centro"},
                                {"label": "Entre Ríos",            "value": "entre_rios"},
                                {"label": "Buenos Aires Norte",    "value": "buenos_aires_n"},
                                {"label": "La Pampa",              "value": "la_pampa"},
                                {"label": "Chaco / NOA",           "value": "chaco"},
                            ],
                            value="pampa_humeda",
                            clearable=False,
                            style={"width": "200px", "fontSize": "13px"},
                            placeholder="Zona...",
                        ),

                        # Cultivo
                        dcc.Dropdown(
                            id="cultivo-selector", searchable=False,
                            options=[
                                {"label": "Soja",     "value": "soja"},
                                {"label": "Maíz",     "value": "maiz"},
                                {"label": "Trigo",    "value": "trigo"},
                                {"label": "Girasol",  "value": "girasol"},
                            ],
                            value="soja",
                            clearable=False,
                            style={"width": "140px", "fontSize": "13px"},
                            placeholder="Cultivo...",
                        ),

                        # Campaña
                        dcc.Dropdown(
                            id="campaña-selector", searchable=False,
                            options=[{"label": f"Campaña {etiqueta}", "value": valor}
                                     for valor, etiqueta in CAMPANIAS],
                            value=CAMPANIA_ACTUAL,
                            clearable=False,
                            style={"width": "160px", "fontSize": "13px"},
                            placeholder="Campaña...",
                        ),

                        html.Button(
                            "Actualizar",
                            id="btn-analizar",
                            style={
                                "backgroundColor": COLORES["azul"],
                                "color": "#fff",
                                "border": "none",
                                "borderRadius": "8px",
                                "padding": "8px 18px",
                                "fontSize": "13px",
                                "cursor": "pointer",
                                "fontWeight": "500",
                            },
                        ),

                        # empresa-selector oculto para mantener compatibilidad
                        # con callbacks existentes — siempre vale "agro"
                        dcc.Dropdown(
                            id="empresa-selector",
                            options=[{"label": "agro", "value": "agro"}],
                            value="agro",
                            clearable=False,
                            style={"display": "none"},
                        ),

                        html.Div(id="datasource-badge"),
                    ],
                ),
            ],
        ),

        # ── Contenido principal — 2 columnas ────────────────
        html.Div(className="argo-main", style={"padding": "16px 20px"}, children=[

            html.Div(id="atajos", style=_card({"marginBottom": "14px"})),

            # ══ GRILLA PRINCIPAL: izquierda + derecha ══════════
            html.Div(className="argo-grid", style={
                "display": "grid",
                "gridTemplateColumns": "1fr 320px",
                "gap": "14px",
                "alignItems": "start",
            }, children=[

                # ══ COLUMNA IZQUIERDA ══════════════════════════
                html.Div(style={"display": "flex", "flexDirection": "column", "gap": "12px"},
                children=[

                    # ── SCORE PRINCIPAL ──────────────────────
                    html.Div(style=_card(), children=[
                        html.Div(style={
                            "display": "flex", "alignItems": "center",
                            "gap": "8px", "marginBottom": "14px",
                        }, children=[
                            html.Div(style={"width": "3px", "height": "14px",
                                           "backgroundColor": COLORES["ALTO"],
                                           "borderRadius": "2px"}),
                            html.Div(id="score-zona-label", style={
                                "fontSize": "10px", "fontWeight": "700",
                                "color": COLORES["texto2"], "textTransform": "uppercase",
                                "letterSpacing": "0.08em",
                            }, children="Riesgo operacional"),
                        ]),
                        html.Div(className="argo-score", style={"display": "flex", "alignItems": "flex-start", "gap": "20px"},
                        children=[
                            html.Div(id="panel-score"),
                            html.Div(style={"flex": "1"}, children=[
                                html.Div(id="panel-situacion"),
                            ]),
                        ]),
                    ]),

                    # ── KPIs FILA ────────────────────────────
                    html.Div(id="kpi-row", className="Argo-kpi-row"),

                    # ── ALERTAS ──────────────────────────────
                    html.Div(style=_card(), children=[
                        html.Div(style={
                            "display": "flex", "alignItems": "center",
                            "gap": "8px", "marginBottom": "12px",
                        }, children=[
                            html.Div(style={"width": "3px", "height": "14px",
                                           "backgroundColor": COLORES["CRITICO"],
                                           "borderRadius": "2px"}),
                            html.Div("Alertas activas", style={
                                "fontSize": "10px", "fontWeight": "700",
                                "color": COLORES["texto2"], "textTransform": "uppercase",
                                "letterSpacing": "0.08em",
                            }),
                        ]),
                        html.Div(id="panel-alertas"),
                    ]),

                    # ── PRECIOS CBOT ─────────────────────────
                    html.Div(style=_card(), children=[
                        html.Div(style={
                            "display": "flex", "alignItems": "center",
                            "gap": "8px", "marginBottom": "12px",
                        }, children=[
                            html.Div(style={"width": "3px", "height": "14px",
                                           "backgroundColor": COLORES["azul"],
                                           "borderRadius": "2px"}),
                            html.Div(id="global-timestamp", style={
                                "fontSize": "10px", "fontWeight": "700",
                                "color": COLORES["texto2"], "textTransform": "uppercase",
                                "letterSpacing": "0.08em",
                            }, children="Precios CBOT Chicago"),
                        ]),
                        html.Div(id="panel-global-precios"),
                    ]),

                    # ── ZONA AGRO ────────────────────────────
                    html.Div(
                        id="zona-agro-wrapper",
                        style=_card(),
                        children=[
                            html.Div(style={
                                "display": "flex", "alignItems": "center",
                                "gap": "8px", "marginBottom": "12px",
                            }, children=[
                                html.Div(style={"width": "3px", "height": "14px",
                                               "backgroundColor": COLORES["BAJO"],
                                               "borderRadius": "2px"}),
                                html.Div("Decisión de venta agropecuaria", style={
                                    "fontSize": "10px", "fontWeight": "700",
                                    "color": COLORES["texto2"], "textTransform": "uppercase",
                                    "letterSpacing": "0.08em",
                                }),
                            ]),
                            html.Div(id="panel-agro-decision"),
                            _panel_valores_manuales(),
                        ],
                    ),

                    # ── DATOS DE LOGÍSTICA ───────────────────
                    _panel_logistica(),

                    # ── MARGEN POR HECTÁREA ──────────────────
                    _panel_margen(),

                    # ── COMPARADOR DE CULTIVOS ───────────────
                    _panel_comparador(),

                    # ── PESO DEL CAMIÓN ──────────────────────
                    _panel_peso(),

                    # ── ZONA 3 ANÁLISIS ──────────────────────
                    html.Div(style={
                        "display": "flex", "alignItems": "center",
                        "gap": "10px", "marginTop": "4px",
                    }, children=[
                        html.Div(style={"width": "3px", "height": "14px",
                                       "backgroundColor": COLORES["borde"],
                                       "borderRadius": "2px"}),
                        html.Div("Análisis profundo", style={
                            "fontSize": "10px", "fontWeight": "700",
                            "color": COLORES["texto2"], "textTransform": "uppercase",
                            "letterSpacing": "0.08em",
                        }),
                        html.Button(
                            "▼ Ver análisis completo",
                            id="btn-zona3",
                            style={
                                "fontSize": "11px", "color": COLORES["texto2"],
                                "backgroundColor": "transparent",
                                "border": f"0.5px solid {COLORES['borde']}",
                                "borderRadius": "6px", "padding": "4px 12px",
                                "cursor": "pointer",
                            },
                        ),
                    ]),
                    html.Div(id="zona3-contenido", style={"display": "none"}, children=[
                        html.Div(className="argo-grid-n", style={
                            "display": "grid", "gridTemplateColumns": "1fr 1fr",
                            "gap": "12px", "marginTop": "12px", "marginBottom": "12px",
                        }, children=[
                            html.Div(id="panel-ranking",    style=_card()),
                            html.Div(id="panel-montecarlo", style=_card()),
                        ]),
                        html.Div(className="argo-grid-n", style={
                            "display": "grid", "gridTemplateColumns": "1fr 1fr",
                            "gap": "12px", "marginBottom": "12px",
                        }, children=[
                            html.Div(id="panel-matriz", style=_card()),
                            html.Div(id="panel-sitrep", style=_card()),
                        ]),
                        html.Div(className="argo-grid-n", style={
                            "display": "grid", "gridTemplateColumns": "1fr 1fr 1fr",
                            "gap": "12px", "marginBottom": "12px",
                        }, children=[
                            html.Div(id="panel-pareto",          style=_card()),
                            html.Div(id="panel-leading-lagging", style=_card()),
                            html.Div(id="panel-bullet",          style=_card()),
                        ]),
                    ]),

                ]),  # fin columna izquierda

                # ══ COLUMNA DERECHA ════════════════════════════
                html.Div(style={"display": "flex", "flexDirection": "column", "gap": "12px"},
                children=[

                    # ── SEMÁFORO + ESTADO ────────────────────
                    html.Div(style=_card(), children=[
                        html.Div(style={
                            "display": "flex", "alignItems": "center",
                            "gap": "8px", "marginBottom": "12px",
                        }, children=[
                            html.Div(style={"width": "3px", "height": "14px",
                                           "backgroundColor": COLORES["MEDIO"],
                                           "borderRadius": "2px"}),
                            html.Div("Estado por categoría", style={
                                "fontSize": "10px", "fontWeight": "700",
                                "color": COLORES["texto2"], "textTransform": "uppercase",
                                "letterSpacing": "0.08em",
                            }),
                        ]),
                        html.Div(id="panel-semaforo"),
                    ]),

                    # ── CALIDAD DE DATOS ─────────────────────
                    html.Div(style=_card(), children=[
                        _lbl("Calidad de datos"),
                        dcc.Loading(html.Div(id="panel-calidad")),
                    ]),

                    # ── SEÑALES DE MERCADO ───────────────────
                    html.Div(style=_card(), children=[
                        html.Div(style={
                            "display": "flex", "alignItems": "center",
                            "gap": "8px", "marginBottom": "12px",
                        }, children=[
                            html.Div(style={"width": "3px", "height": "14px",
                                           "backgroundColor": COLORES["MEDIO"],
                                           "borderRadius": "2px"}),
                            html.Div("Señales de mercado mundial", style={
                                "fontSize": "10px", "fontWeight": "700",
                                "color": COLORES["texto2"], "textTransform": "uppercase",
                                "letterSpacing": "0.08em",
                            }),
                        ]),
                        html.Div(id="panel-global-señales"),
                    ]),

                    # ── RANKING PRODUCTORES ──────────────────
                    html.Div(style=_card(), children=[
                        html.Div(style={
                            "display": "flex", "alignItems": "center",
                            "gap": "8px", "marginBottom": "12px",
                        }, children=[
                            html.Div(style={"width": "3px", "height": "14px",
                                           "backgroundColor": COLORES["BAJO"],
                                           "borderRadius": "2px"}),
                            html.Div("Top 10 productores — Soja", style={
                                "fontSize": "10px", "fontWeight": "700",
                                "color": COLORES["texto2"], "textTransform": "uppercase",
                                "letterSpacing": "0.08em",
                            }),
                        ]),
                        html.Div(id="panel-global-ranking"),
                    ]),

                    # ── OFERTA Y DEMANDA USDA ────────────────
                    html.Div(style=_card(), children=[
                        html.Div(style={
                            "display": "flex", "alignItems": "center",
                            "gap": "8px", "marginBottom": "12px",
                        }, children=[
                            html.Div(style={"width": "3px", "height": "14px",
                                           "backgroundColor": COLORES["azul"],
                                           "borderRadius": "2px"}),
                            html.Div("Oferta y demanda mundial", style={
                                "fontSize": "10px", "fontWeight": "700",
                                "color": COLORES["texto2"], "textTransform": "uppercase",
                                "letterSpacing": "0.08em",
                            }),
                        ]),
                        html.Div(id="panel-global-usda"),
                    ]),

                    # ── MAPA AGRO ────────────────────────────
                    html.Div(style=_card({"padding": "10px 12px"}), children=[
                        html.Div(style={
                            "display": "flex", "alignItems": "center",
                            "gap": "8px", "marginBottom": "8px",
                        }, children=[
                            html.Div(style={"width": "3px", "height": "14px",
                                           "backgroundColor": COLORES["azul"],
                                           "borderRadius": "2px"}),
                            html.Div("Zonas agrícolas", style={
                                "fontSize": "10px", "fontWeight": "700",
                                "color": COLORES["texto2"], "textTransform": "uppercase",
                                "letterSpacing": "0.08em",
                            }),
                        ]),
                        html.Div(id="panel-mapa"),
                    ]),

                ]),  # fin columna derecha

            ]),  # fin grilla principal

            # ── Stores e Intervals ───────────────────────────
            dcc.Store(id="store-sitrep"),
            dcc.Store(id="store-montecarlo"),
            dcc.Store(id="store-history"),
            dcc.Store(id="store-datasource"),
            dcc.Interval(id="auto-refresh", interval=5*60*1000, n_intervals=0),
            # Carga única de los valores manuales guardados en el servidor
            dcc.Interval(id="carga-manuales", interval=500, max_intervals=1),

        ]),  # fin padding div
    ],
)  # fin app.layout

# ── Módulos integrados (agro + sostenimiento) ─────────────────
_ui = ops.Ui(COLORES, _card, _lbl)
ops.integrar(app.layout, _ui)
ops.registrar(app, _ui)
acceso.proteger(server)


# ════════════════════════════════════════════════════════════
# CALLBACKS
# ════════════════════════════════════════════════════════════

# ── Score zona label ─────────────────────────────────────────
@app.callback(
    Output("score-zona-label", "children"),
    Input("store-sitrep", "data"),
)
def actualizar_score_zona_label(data):
    if not data:
        return "Riesgo operacional"
    ctx = data.get("contexto_label") or data.get("zona_label", "")
    return f"Riesgo operacional — {ctx}" if ctx else "Riesgo operacional"


# ── 1. Análisis principal ────────────────────────────────────
@app.callback(
    Output("store-sitrep",      "data"),
    Output("store-montecarlo",  "data"),
    Output("store-history",     "data"),
    Output("store-datasource",  "data"),
    Input("btn-analizar",  "n_clicks"),
    Input("auto-refresh",  "n_intervals"),
    Input("log-camiones",  "value"),
    Input("log-silo",      "value"),
    State("empresa-selector",  "value"),
    State("zona-selector",     "value"),
    State("cultivo-selector",  "value"),
    State("campaña-selector",  "value"),
    State("store-history",     "data"),
    prevent_initial_call=False,
)
def correr_analisis(n_clicks, n_intervals, camiones, silo, empresa_id, zona, cultivo, campaña, history_data):

    # ── Etiquetas legibles de zona/cultivo/campaña ────────────
    zona_labels = {
        "pampa_humeda":    "Pampa Húmeda",
        "cordoba_sur":     "Córdoba Sur",
        "santa_fe_centro": "Santa Fe Centro",
        "entre_rios":      "Entre Ríos",
        "buenos_aires_n":  "Buenos Aires Norte",
        "la_pampa":        "La Pampa",
        "chaco":           "Chaco / NOA",
    }
    cultivo_labels = {
        "soja": "Soja", "maiz": "Maíz",
        "trigo": "Trigo", "girasol": "Girasol",
    }
    campaña_labels = CAMPANIA_LABELS

    zona_label    = zona_labels.get(zona or "pampa_humeda", "Pampa Húmeda")
    cultivo_label = cultivo_labels.get(cultivo or "soja", "Soja")
    campaña_label = campaña_labels.get(campaña or CAMPANIA_ACTUAL, CAMPANIAS[0][1])
    contexto_label = f"{zona_label} · {cultivo_label} · Campaña {campaña_label}"

    # Coordenadas de la zona seleccionada
    coords_zona = {
        "pampa_humeda":    (-33.0, -61.0),
        "cordoba_sur":     (-33.5, -63.5),
        "santa_fe_centro": (-31.5, -61.5),
        "entre_rios":      (-32.0, -58.5),
        "buenos_aires_n":  (-35.0, -60.0),
        "la_pampa":        (-36.5, -64.5),
        "chaco":           (-27.0, -61.0),
    }
    lat, lon = coords_zona.get(zona or "pampa_humeda", (-33.0, -61.0))

    emp = EMPRESAS[empresa_id]
    # Sobreescribir lat/lon/lugar con los de la zona seleccionada
    emp_efectivo = {**emp, "lat": lat, "lon": lon, "lugar": zona_label}

    # ── Datos: solo lo que responden las fuentes. Sin relleno: lo que falta
    #    queda como "sin dato" y el riesgo que depende de ello no se puntúa.
    lecturas: list = []
    if CONECTORES_DISPONIBLE and _conector:
        try:
            snap = _conector.snapshot_completo(
                lat=emp_efectivo.get("lat", -34.6037),
                lon=emp_efectivo.get("lon", -58.3816),
                lugar=emp_efectivo.get("lugar", "Argentina"),
            )
            lecturas = _conector.snapshot_a_lecturas(snap)
        except Exception as e:
            log.warning(f"Fallo al obtener datos ({e})")
    # Datos propios: se suman solo si el usuario los cargó (0 es un dato válido)
    for nombre, valor in (("camiones_disponibles", camiones),
                          ("capacidad_silo_libre_tn", silo)):
        if valor is not None and valor >= 0:
            lecturas.append(LecturaIndicador(nombre, float(valor), fuente="manual"))
    fuentes = _origen_lecturas(emp.get("config_data", {}), lecturas)

    # ── Engine
    engine = ArgoEngine(emp["config"])
    sitrep = engine.analizar(lecturas, capacidad_mitigacion=0.55)
    sitrep_dict = sitrep.to_dict()
    sitrep_dict["fuentes"] = fuentes
    sitrep_dict["lecturas"] = {l.nombre: l.valor for l in lecturas}
    # Inyectar contexto de zona/cultivo/campaña para reemplazar nombre de empresa
    sitrep_dict["contexto_label"] = contexto_label
    sitrep_dict["zona_label"]     = zona_label
    sitrep_dict["cultivo_label"]  = cultivo_label

    # ── Monte Carlo (3 000 sim para velocidad en dashboard)
    mc_dict: dict = {}
    if MONTECARLO_DISPONIBLE and sitrep_dict["score_global"] is not None:
        try:
            sim = SimuladorMonteCarlo(emp["config"])
            resultado_mc = sim.simular(lecturas, n_simulaciones=3_000)
            mc_dict = resultado_mc.to_dict()
        except Exception as e:
            mc_dict = {"error": str(e)}

    # ── Historial (por empresa, últimos 12 puntos)
    if history_data is None:
        history_data = {}

    hist = history_data.get(empresa_id, {
        "scores": [], "n_criticos": [], "n_altos": [], "n_alertas": [],
    })
    if sitrep_dict["score_global"] is not None:
        hist["scores"].append(sitrep_dict["score_global"])
    hist["n_criticos"].append(sum(1 for r in sitrep_dict["riesgos"]
                                  if r["nivel"] == "CRITICO"))
    hist["n_altos"].append(sum(1 for r in sitrep_dict["riesgos"]
                               if r["nivel"] == "ALTO"))
    hist["n_alertas"].append(len(sitrep_dict.get("alertas_activas", [])))
    for k in hist:
        hist[k] = hist[k][-12:]

    history_data[empresa_id] = hist
    # ── Resumen de fuentes para el badge
    n_real    = sum(1 for v in fuentes.values() if v == "en vivo")
    n_total   = len(fuentes)
    datasource = {
        "n_real":   n_real,
        "n_total":  n_total,
        "fuentes":  fuentes,
        "timestamp": sitrep_dict["timestamp"],
        "conectores": CONECTORES_DISPONIBLE,
    }

    return sitrep_dict, mc_dict, history_data, datasource


# ── 2. KPI row con sparklines ────────────────────────────────
@app.callback(
    Output("kpi-row", "children"),
    Input("store-sitrep", "data"),
    Input("store-history", "data"),
    State("empresa-selector", "value"),
)
def actualizar_kpis(data, history_data, empresa_id):
    if not data:
        return []

    riesgos  = data["riesgos"]
    n_crit   = sum(1 for r in riesgos if r["nivel"] == "CRITICO")
    n_alto   = sum(1 for r in riesgos if r["nivel"] == "ALTO")
    score    = data["score_global"]
    n_alert  = len(data.get("alertas_activas", []))

    hist = (history_data or {}).get(empresa_id, {})

    def _tendencia(serie: list) -> str:
        if len(serie) < 2:
            return ""
        delta = serie[-1] - serie[-2]
        if abs(delta) < 0.005:
            return "sin cambio"
        arrow = "↑" if delta > 0 else "↓"
        return f"{arrow} {abs(delta)*100:.0f} pts vs anterior"

    def kpi_card(titulo, valor_str, color, subtitulo, spark_data, spark_color):
        spark = []
        if spark_data and len(spark_data) >= 2:
            fig = _fig_spark(spark_data, spark_color)
            spark = [dcc.Graph(figure=fig, config={"displayModeBar": False},
                               style={"height": "36px", "marginTop": "6px"})]
        return html.Div(style=_card({"padding": "14px 18px"}), children=[
            html.Div(titulo, style={
                "fontSize": "11px", "color": COLORES["texto2"],
                "fontWeight": "500", "textTransform": "uppercase",
                "letterSpacing": "0.05em", "marginBottom": "6px",
            }),
            html.Div(valor_str, style={
                "fontSize": "28px", "fontWeight": "600",
                "color": color, "lineHeight": "1",
            }),
            html.Div(subtitulo, style={
                "fontSize": "11px", "color": COLORES["texto2"], "marginTop": "3px",
            }),
            *spark,
        ])

    scores_hist = hist.get("scores", [])
    crit_hist   = hist.get("n_criticos", [])

    return [
        kpi_card(
            "Score operacional",
            "N/D" if score is None else f"{int(score*100)}/100",
            COLORES[data["nivel_global"]],
            "datos insuficientes" if score is None else f"Nivel {data['nivel_global']}",
            scores_hist,
            COLORES[data["nivel_global"]],
        ),
        kpi_card(
            "Críticos",
            str(n_crit),
            COLORES["CRITICO"],
            _tendencia(crit_hist) or "acción inmediata",
            crit_hist,
            COLORES["CRITICO"],
        ),
        kpi_card(
            "Altos",
            str(n_alto),
            COLORES["ALTO"],
            "revisión requerida",
            hist.get("n_altos", []),
            COLORES["ALTO"],
        ),
        kpi_card(
            "Alertas activas",
            str(n_alert),
            COLORES["azul"],
            f"{len(_evaluados(data))} de {len(riesgos)} riesgos evaluados",
            hist.get("n_alertas", []),
            COLORES["azul"],
        ),
    ]


# ── 3. Bullet chart ──────────────────────────────────────────
@app.callback(
    Output("panel-bullet", "children"),
    Input("store-sitrep", "data"),
    State("empresa-selector", "value"),
)
def actualizar_bullet(data, empresa_id):
    if not data:
        return []

    lecturas_dict = data.get("lecturas", {})
    metricas = _metricas_bullet(empresa_id, lecturas_dict)
    if not metricas:
        return [_lbl("Bullet chart"), html.Div("Sin datos para calcular estas métricas.",
                style={"fontSize": "12px", "color": COLORES["texto2"]})]

    fig = _fig_bullet(metricas)

    leyenda = html.Div(
        style={"display": "flex", "gap": "12px", "marginTop": "8px",
               "flexWrap": "wrap"},
        children=[
            html.Div(style={"display": "flex", "alignItems": "center", "gap": "4px"},
                     children=[
                         html.Div(style={"width": "20px", "height": "6px",
                                         "borderRadius": "2px", "backgroundColor": c}),
                         html.Div(l, style={"fontSize": "10px",
                                            "color": COLORES["texto2"]}),
                     ])
            for l, c in [
                ("zona crítica", COLORES["fondo_critico"]),
                ("zona alerta",  COLORES["fondo_medio"]),
                ("zona ok",      COLORES["fondo_bajo"]),
            ]
        ] + [
            html.Div(style={"display": "flex", "alignItems": "center", "gap": "4px"},
                     children=[
                         html.Div(style={"width": "2px", "height": "12px",
                                         "backgroundColor": COLORES["texto"]}),
                         html.Div("objetivo", style={"fontSize": "10px",
                                                     "color": COLORES["texto2"]}),
                     ])
        ],
    )
    return [_lbl("Desempeño vs objetivo"),
            dcc.Graph(figure=fig, config={"displayModeBar": False}),
            leyenda]


# ── 4. Ranking ───────────────────────────────────────────────
@app.callback(Output("panel-ranking", "children"), Input("store-sitrep", "data"))
def actualizar_ranking(data):
    if not data:
        return []
    riesgos = sorted(_evaluados(data), key=lambda r: r["score"], reverse=True)
    sin_datos = [r["nombre"] for r in data["riesgos"] if r["score"] is None]
    nota = [html.Div(f"Sin datos (no evaluados): {', '.join(sin_datos)}",
                     style={"fontSize": "11px", "color": COLORES["texto2"],
                            "marginTop": "6px"})] if sin_datos else []
    if not riesgos:
        return [_lbl("Ranking de riesgos"), *nota]
    df = pd.DataFrame([{
        "Riesgo":   r["nombre"],
        "Score":    round(r["score"] * 100),
        "Nivel":    r["nivel"],
        "Color":    COLORES[r["nivel"]],
    } for r in riesgos])

    fig = go.Figure()
    for _, row in df.iterrows():
        fig.add_trace(go.Bar(
            x=[row["Score"]], y=[row["Riesgo"]],
            orientation="h",
            marker_color=row["Color"], marker_line_width=0,
            text=f"  {row['Nivel']}  {row['Score']}/100",
            textposition="inside",
            textfont={"size": 11, "color": "#fff"},
            showlegend=False,
            hovertemplate=f"<b>{row['Riesgo']}</b><br>Score: {row['Score']}/100<br>Nivel: {row['Nivel']}<extra></extra>",
        ))
    fig.update_layout(
        margin=dict(l=0, r=10, t=0, b=0),
        height=max(160, len(riesgos) * 52),
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        xaxis=dict(range=[0, 100], showgrid=True, gridcolor=COLORES["borde"],
                   gridwidth=0.5, tickfont={"size": 10}),
        yaxis=dict(showgrid=False, tickfont={"size": 12}),
        barmode="relative", bargap=0.3, font={"family": "system-ui"},
    )
    return [_lbl("Ranking de riesgos"),
            dcc.Graph(figure=fig, config={"displayModeBar": False}), *nota]


# ── 5. Alertas ───────────────────────────────────────────────
@app.callback(Output("panel-alertas", "children"), Input("store-sitrep", "data"))
def actualizar_alertas(data):
    if not data:
        return []
    alertas = data.get("alertas_activas", [])
    items = []
    if not alertas:
        faltan = len(data["riesgos"]) - len(_evaluados(data))
        items.append(html.Div(
            "Sin alertas activas" + (f" · {faltan} riesgo(s) sin datos" if faltan else ""),
            style={"fontSize": "13px", "color": COLORES["texto2"],
                   "textAlign": "center", "padding": "20px 0"}))
    else:
        for alerta in alertas:
            es_crit  = "CRÍTICO" in alerta or "⛔" in alerta or "🔴" in alerta
            color_bg = COLORES["fondo_critico"] if es_crit else COLORES["fondo_medio"]
            color_tx = "#791F1F" if es_crit else "#633806"
            texto = alerta.replace("🔴 ","").replace("🟡 ","").replace("⛔ ","")
            items.append(html.Div(texto, style={
                "backgroundColor": color_bg, "color": color_tx,
                "fontSize": "11px", "borderRadius": "8px",
                "padding": "10px 12px", "marginBottom": "8px", "lineHeight": "1.5",
            }))
    return [_lbl(f"Alertas activas ({len(alertas)})"), *items]


# ── 6. Semáforo por categoría ────────────────────────────────
_COLOR_CALIDAD = {
    "OK": "BAJO", "ATRASADA": "MEDIO", "PARCIAL": "MEDIO",
    "REFERENCIA": "MEDIO", "SIN DATOS": "CRITICO",
}


@app.callback(Output("panel-calidad", "children"), Input("auto-refresh", "n_intervals"))
def actualizar_calidad(_n):
    informe = evaluar_fuentes()
    fuentes = informe["fuentes"]
    al_dia = sum(1 for f in fuentes if f["estado"] == "OK")
    filas = []
    for f in fuentes:
        color = COLORES.get(_COLOR_CALIDAD.get(f["estado"]), COLORES["texto2"])
        datos = [] if f["frecuencia"] == "—" else [f"frecuencia: {f['frecuencia']}"]
        if f["ultimo_dato"]:
            datos.append(f"último dato {f['ultimo_dato']}")
        if f["registros"] is not None:
            datos.append(f"registros: {f['registros']}")
        filas.append(html.Div(
            style={"padding": "7px 0", "borderBottom": f"0.5px solid {COLORES['borde']}"},
            children=[
                html.Div(style={"display": "flex", "gap": "8px"}, children=[
                    html.Div(f["nombre"], style={"fontSize": "12px", "flex": "1",
                                                 "color": COLORES["texto"]}),
                    html.Div(f["estado"], style={"fontSize": "10px", "fontWeight": "700",
                                                 "color": color, "whiteSpace": "nowrap"}),
                ]),
                html.Div(" · ".join(datos + ([f["detalle"]] if f["detalle"] else [])),
                         style={"fontSize": "10px", "color": COLORES["texto2"]}),
            ],
        ))
    return [
        html.Div(f"{al_dia} de {len(fuentes)} fuentes al día · comprobado {informe['consultado']}",
                 style={"fontSize": "11px", "color": COLORES["texto2"], "marginBottom": "4px"}),
        *filas,
    ]


@app.callback(Output("panel-semaforo", "children"), Input("store-sitrep", "data"))
def actualizar_semaforo(data):
    if not data:
        return []

    # Peor nivel por categoría
    cat_nivel: dict[str, int] = {}
    for r in data["riesgos"]:
        cat = r["categoria"]
        nivel_n = NIVEL_ORDEN.get(r["nivel"], 0)
        cat_nivel[cat] = max(cat_nivel.get(cat, 0), nivel_n)

    orden_inv = {v: k for k, v in NIVEL_ORDEN.items()}
    filas = []
    for cat, nivel_n in sorted(cat_nivel.items(),
                                key=lambda x: x[1], reverse=True):
        nivel = orden_inv[nivel_n]
        filas.append(html.Div(
            style={"display": "flex", "alignItems": "center", "gap": "8px",
                   "padding": "7px 0",
                   "borderBottom": f"0.5px solid {COLORES['borde']}"},
            children=[
                html.Div(style={
                    "width": "10px", "height": "10px", "borderRadius": "50%",
                    "backgroundColor": COLORES[nivel], "flexShrink": "0",
                }),
                html.Div(cat.capitalize(),
                         style={"fontSize": "12px", "flex": "1",
                                "color": COLORES["texto"]}),
                html.Div(nivel.replace("_", " "),
                         style={"fontSize": "10px", "fontWeight": "500",
                                "color": COLORES[nivel]}),
            ],
        ))

    return [_lbl("Estado por categoría"), *filas]


# ── 7. Leading / Lagging ─────────────────────────────────────
@app.callback(
    Output("panel-leading-lagging", "children"),
    Input("store-sitrep", "data"),
    State("empresa-selector", "value"),
)
def actualizar_leading_lagging(data, empresa_id):
    if not data:
        return []

    leading, lagging = _leading_lagging(data, empresa_id)

    def tipo_badge(tipo, color_bg, color_txt):
        return html.Span(tipo, style={
            "fontSize": "9px", "fontWeight": "500", "padding": "2px 5px",
            "borderRadius": "3px", "letterSpacing": "0.03em",
            "backgroundColor": color_bg, "color": color_txt,
            "whiteSpace": "nowrap",
        })

    def fila(nombre, tipo_node, estado, color_estado):
        return html.Div(
            style={
                "display": "flex", "alignItems": "center",
                "justifyContent": "space-between",
                "gap": "8px", "padding": "5px 8px",
                "borderRadius": "6px", "marginBottom": "4px",
                "backgroundColor": COLORES["fondo"],
            },
            children=[
                html.Div(style={"display": "flex", "alignItems": "center", "gap": "8px"},
                         children=[
                             tipo_node,
                             html.Div(nombre, style={"fontSize": "12px",
                                                     "color": COLORES["texto"]}),
                         ]),
                html.Div(estado, style={"fontSize": "11px", "fontWeight": "600",
                                        "color": color_estado, "flexShrink": "0"}),
            ],
        )

    filas_lagging = [fila(
        l["nombre"],
        tipo_badge("LAGGING", COLORES["fondo_critico"], "#A32D2D"),
        l["estado"], l["color"],
    ) for l in lagging] or [html.Div("Sin disparos activos",
        style={"fontSize": "11px", "color": COLORES["texto2"]})]

    filas_leading = [fila(
        l["nombre"],
        tipo_badge("LEADING", "#E6F1FB", "#185FA5"),
        l["estado"], l["color"],
    ) for l in leading] or [html.Div("Sin datos",
        style={"fontSize": "11px", "color": COLORES["texto2"]})]

    col_lagging = html.Div([
        html.Div("Reactivos (lagging)", style={
            "fontSize": "10px", "fontWeight": "500", "color": "#A32D2D",
            "textTransform": "uppercase", "letterSpacing": "0.06em",
            "marginBottom": "8px",
        }),
        *filas_lagging,
    ], style={"flex": "1"})

    col_leading = html.Div([
        html.Div("Proactivos (leading)", style={
            "fontSize": "10px", "fontWeight": "500", "color": "#185FA5",
            "textTransform": "uppercase", "letterSpacing": "0.06em",
            "marginBottom": "8px",
        }),
        *filas_leading,
    ], style={"flex": "1", "paddingTop": "16px",
              "borderTop": f"0.5px solid {COLORES['borde']}"})

    return [
        _lbl("Indicadores leading vs lagging"),
        html.Div(style={"display": "flex", "flexDirection": "column", "gap": "16px"},
                 children=[col_lagging, col_leading]),
    ]


# ── 8. Pareto ────────────────────────────────────────────────
@app.callback(Output("panel-pareto", "children"), Input("store-sitrep", "data"))
def actualizar_pareto(data):
    if not data:
        return []

    riesgos = sorted(_evaluados(data), key=lambda r: r["score"], reverse=True)
    if not riesgos:
        return [_lbl("Pareto de impacto"),
                html.Div("Sin datos.", style={"fontSize": "12px", "color": COLORES["texto2"]})]
    total_score = sum(r["score"] for r in riesgos) or 1

    filas = []
    acum = 0
    for r in riesgos:
        pct = r["score"] / total_score * 100
        acum += pct
        color = COLORES[r["nivel"]]
        nombre_corto = r["nombre"][:22] + "…" if len(r["nombre"]) > 22 else r["nombre"]
        filas.append(html.Div(
            style={"display": "flex", "alignItems": "center", "gap": "8px",
                   "marginBottom": "8px"},
            children=[
                html.Div(r["nombre"],
                         style={"fontSize": "12px", "color": COLORES["texto"],
                                "flex": "1", "lineHeight": "1.3"}),
                html.Div(style={"flex": "1", "height": "8px", "borderRadius": "3px",
                                "backgroundColor": COLORES["fondo"],
                                "position": "relative"},
                         children=[html.Div(style={
                             "width": f"{pct:.0f}%", "height": "100%",
                             "borderRadius": "3px", "backgroundColor": color,
                         })]),
                html.Div(f"{pct:.0f}%",
                         style={"fontSize": "10px", "color": color,
                                "fontWeight": "500", "width": "30px",
                                "textAlign": "right"}),
            ],
        ))

    top_n = next((i + 1 for i in range(len(riesgos))
                  if sum(r["score"] for r in riesgos[:i+1]) / total_score >= 0.7),
                 len(riesgos))

    return [
        _lbl("Pareto de impacto"),
        *filas,
        html.Div(
            f"Los {top_n} primeros concentran el 70% del riesgo total",
            style={"fontSize": "10px", "color": COLORES["texto2"],
                   "marginTop": "8px", "paddingTop": "8px",
                   "borderTop": f"0.5px solid {COLORES['borde']}"},
        ),
    ]


# ── 9. Matriz ────────────────────────────────────────────────
@app.callback(Output("panel-matriz", "children"), Input("store-sitrep", "data"))
def actualizar_matriz(data):
    if not data:
        return []
    riesgos = _evaluados(data)
    fig = go.Figure()
    for x0, x1, y0, y1, color in [
        (0.0, 0.3,  0.0, 0.3,  COLORES["fondo_bajo"]),
        (0.3, 0.55, 0.0, 0.55, COLORES["fondo_medio"]),
        (0.55,0.75, 0.0, 0.75, COLORES["fondo_alto"]),
        (0.75,1.0,  0.0, 1.0,  COLORES["fondo_critico"]),
    ]:
        fig.add_shape(type="rect", x0=x0, x1=x1, y0=y0, y1=y1,
                      fillcolor=color, line_width=0, layer="below")
    for r in riesgos:
        fig.add_trace(go.Scatter(
            x=[r["probabilidad"]], y=[r["impacto"]],
            mode="markers+text",
            marker=dict(size=max(14, int(r["score"] * 28)),
                        color=COLORES[r["nivel"]],
                        line=dict(color="#fff", width=2), opacity=0.92),
            text=[r["nombre"].split(" ")[0][:12]],
            textposition="top center",
            textfont=dict(size=10, color=COLORES["texto"]),
            name=r["nombre"],
            hovertemplate=(
                f"<b>{r['nombre']}</b><br>"
                f"Probabilidad: {r['probabilidad']:.2f}<br>"
                f"Impacto: {r['impacto']:.2f}<br>"
                f"Score: {int(r['score']*100)}/100<br>"
                f"Nivel: {r['nivel']}<extra></extra>"
            ),
        ))
    fig.update_layout(
        margin=dict(l=40, r=20, t=20, b=40),
        height=300,
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        showlegend=False,
        xaxis=dict(title="Probabilidad", range=[0, 1],
                   gridcolor=COLORES["borde"], gridwidth=0.5, tickformat=".0%"),
        yaxis=dict(title="Impacto", range=[0, 1],
                   gridcolor=COLORES["borde"], gridwidth=0.5, tickformat=".0%"),
        font={"family": "system-ui", "size": 11},
        hovermode="closest",
    )
    return [
        _lbl("Matriz probabilidad × impacto"),
        dcc.Graph(figure=fig, config={"displayModeBar": False}),
        html.Div(
            style={"display": "flex", "gap": "12px", "marginTop": "8px",
                   "justifyContent": "center"},
            children=[
                html.Div(
                    style={"display": "flex", "alignItems": "center", "gap": "5px"},
                    children=[
                        html.Div(style={"width": "10px", "height": "10px",
                                        "borderRadius": "50%", "backgroundColor": c}),
                        html.Div(l, style={"fontSize": "11px",
                                           "color": COLORES["texto2"]}),
                    ]
                )
                for l, c in [
                    ("Bajo",   COLORES["BAJO"]),
                    ("Medio",  COLORES["MEDIO"]),
                    ("Alto",   COLORES["ALTO"]),
                    ("Crítico",COLORES["CRITICO"]),
                ]
            ],
        ),
    ]


# ── 10. SITREP ───────────────────────────────────────────────
@app.callback(Output("panel-sitrep", "children"), Input("store-sitrep", "data"))
def actualizar_sitrep(data):
    if not data:
        return []

    contexto = data.get("contexto_label", "")
    zona     = data.get("zona_label", "")

    # Reemplazar nombre de empresa en el resumen ejecutivo
    resumen = data["resumen_ejecutivo"]
    for empresa_ficticia in [
        "Cooperativa Agropecuaria Pampa Sur",
        "ACA Agropecuaria Coop. Ltda.",
        "Transportadora del Sur S.A.",
        "YPF Vaca Muerta",
        "Pan American Energy S.A.",
        "Andreani Logística S.A.",
        "Cooperativa",
    ]:
        if empresa_ficticia in resumen:
            resumen = resumen.replace(empresa_ficticia, contexto or zona or "Zona seleccionada")

    lineas = resumen.split("\n")
    items = [_lbl("SITREP Ejecutivo")]

    # Subtítulo de contexto
    if contexto:
        items.append(html.Div(contexto, style={
            "fontSize": "11px", "color": COLORES["azul"],
            "fontWeight": "500", "marginBottom": "10px",
            "letterSpacing": "0.04em",
        }))

    for linea in lineas:
        if not linea.strip():
            items.append(html.Div(style={"height": "6px"}))
        elif linea.startswith("SITREP") or linea.startswith("Argo"):
            items.append(html.Div(linea, style={
                "fontSize": "14px", "fontWeight": "600",
                "color": COLORES["texto"], "marginBottom": "4px",
            }))
        elif linea.startswith("CRÍTICO"):
            items.append(html.Div(linea, style={
                "fontSize": "12px", "color": COLORES["CRITICO"],
                "fontWeight": "500", "backgroundColor": COLORES["fondo_critico"],
                "padding": "8px 10px", "borderRadius": "6px", "marginBottom": "6px",
            }))
        elif linea.startswith("ALTO"):
            items.append(html.Div(linea, style={
                "fontSize": "12px", "color": COLORES["ALTO"],
                "fontWeight": "500", "backgroundColor": COLORES["fondo_alto"],
                "padding": "8px 10px", "borderRadius": "6px", "marginBottom": "6px",
            }))
        else:
            items.append(html.Div(linea, style={
                "fontSize": "12px", "color": COLORES["texto2"], "lineHeight": "1.6",
            }))
    return items


# ── 11. Monte Carlo ──────────────────────────────────────────
@app.callback(
    Output("panel-montecarlo", "children"),
    Input("store-montecarlo", "data"),
)
def actualizar_montecarlo(mc):
    if not mc or "error" in mc or not mc.get("percentiles"):
        return [_lbl("Escenarios Monte Carlo"),
                html.Div("Simulación no disponible.",
                         style={"fontSize": "12px", "color": COLORES["texto2"]})]

    p   = mc["percentiles"]
    prb = mc["probabilidades"]
    esc = mc["escenarios"]

    def escenario_card(titulo, valor_frac, nivel):
        v = int(valor_frac * 100)
        color = COLORES[nivel]
        return html.Div(style={
            "textAlign": "center", "padding": "0 12px",
            "borderRight": f"0.5px solid {COLORES['borde']}",
        }, children=[
            html.Div(titulo, style={
                "fontSize": "10px", "color": COLORES["texto2"],
                "fontWeight": "500", "textTransform": "uppercase",
                "letterSpacing": "0.05em", "marginBottom": "4px",
            }),
            html.Div(f"{v}", style={
                "fontSize": "26px", "fontWeight": "600",
                "color": color, "lineHeight": "1",
            }),
            html.Div("/100", style={"fontSize": "11px", "color": COLORES["texto2"]}),
            html.Div(nivel, style={
                "fontSize": "10px", "color": color,
                "backgroundColor": COLORES[f"fondo_{nivel.lower()}"],
                "padding": "2px 8px", "borderRadius": "999px",
                "display": "inline-block", "marginTop": "4px",
            }),
        ])

    # Determinar nivel de cada percentil
    def _nivel(v):
        if v >= 0.75: return "CRITICO"
        if v >= 0.55: return "ALTO"
        if v >= 0.30: return "MEDIO"
        return "BAJO"

    prob_filas = []
    for label, key, nivel in [
        ("BAJO    < 30",  "bajo",    "BAJO"),
        ("MEDIO   30–55", "medio",   "MEDIO"),
        ("ALTO    55–75", "alto",    "ALTO"),
        ("CRÍTICO > 75",  "critico", "CRITICO"),
    ]:
        pct = int(prb.get(key, 0) * 100)
        color = COLORES[nivel]
        prob_filas.append(html.Div(
            style={"display": "flex", "alignItems": "center",
                   "gap": "10px", "marginBottom": "6px"},
            children=[
                html.Div(label, style={"fontSize": "11px",
                                       "color": COLORES["texto"],
                                       "width": "110px"}),
                html.Div(style={"flex": "1", "height": "8px",
                                "borderRadius": "3px",
                                "backgroundColor": COLORES["fondo"],
                                "position": "relative"},
                         children=[html.Div(style={
                             "width": f"{pct}%", "height": "100%",
                             "borderRadius": "3px", "backgroundColor": color,
                         })]),
                html.Div(f"{pct}%", style={"fontSize": "11px",
                                           "fontWeight": "500",
                                           "color": color, "width": "32px",
                                           "textAlign": "right"}),
            ],
        ))

    return [
        _lbl("Escenarios Monte Carlo — 3 000 simulaciones"),
        html.Div(className="argo-grid-4", 
            style={"display": "grid",
                   "gridTemplateColumns": "repeat(4, 1fr)",
                   "gap": "0", "marginBottom": "20px"},
            children=[
                escenario_card("Optimista P10",   esc["optimista"],  _nivel(esc["optimista"])),
                escenario_card("Esperado P50",     esc["esperado"],   _nivel(esc["esperado"])),
                escenario_card("Adverso P90",      esc["pesimista"],  _nivel(esc["pesimista"])),
                html.Div(style={"textAlign": "center", "padding": "0 12px"}, children=[
                    html.Div("Catástrofe P99", style={
                        "fontSize": "10px", "color": COLORES["texto2"],
                        "fontWeight": "500", "textTransform": "uppercase",
                        "letterSpacing": "0.05em", "marginBottom": "4px",
                    }),
                    html.Div(str(int(esc["catastrofe"] * 100)), style={
                        "fontSize": "26px", "fontWeight": "600",
                        "color": COLORES["CRITICO"], "lineHeight": "1",
                    }),
                    html.Div("/100", style={"fontSize": "11px", "color": COLORES["texto2"]}),
                    html.Div(_nivel(esc["catastrofe"]), style={
                        "fontSize": "10px", "color": COLORES["CRITICO"],
                        "backgroundColor": COLORES["fondo_critico"],
                        "padding": "2px 8px", "borderRadius": "999px",
                        "display": "inline-block", "marginTop": "4px",
                    }),
                ]),
            ],
        ),

        html.Div(className="argo-grid-n", 
            style={"display": "grid", "gridTemplateColumns": "1fr 1fr",
                   "gap": "0 40px"},
            children=[
                html.Div([
                    html.Div("Distribución por nivel", style={
                        "fontSize": "11px", "color": COLORES["texto2"],
                        "fontWeight": "500", "textTransform": "uppercase",
                        "letterSpacing": "0.05em", "marginBottom": "10px",
                    }),
                    *prob_filas,
                ]),
                html.Div([
                    html.Div("Recomendación táctica", style={
                        "fontSize": "11px", "color": COLORES["texto2"],
                        "fontWeight": "500", "textTransform": "uppercase",
                        "letterSpacing": "0.05em", "marginBottom": "8px",
                    }),
                    html.Div(
                        mc.get("recomendacion", ""),
                        style={
                            "fontSize": "12px", "lineHeight": "1.7",
                            "color": COLORES["texto"],
                            "backgroundColor": COLORES["fondo"],
                            "padding": "12px 14px", "borderRadius": "8px",
                        },
                    ),
                ]),
            ],
        ),
    ]


# ── 12. Badge de fuente de datos ────────────────────────────
@app.callback(
    Output("datasource-badge", "children"),
    Input("store-datasource", "data"),
)
def actualizar_datasource_badge(ds):
    if not ds:
        return []

    n_real  = ds.get("n_real", 0)
    n_total = ds.get("n_total", 1)
    conectores = ds.get("conectores", False)

    if not conectores:
        return [html.Div(
            "datos simulados",
            style={
                "fontSize": "11px", "color": COLORES["texto2"],
                "backgroundColor": COLORES["fondo"],
                "border": f"0.5px solid {COLORES['borde']}",
                "borderRadius": "999px", "padding": "4px 10px",
            },
        )]

    pct = int(n_real / max(n_total, 1) * 100)
    es_real = n_real == n_total
    color_bg  = COLORES["fondo_bajo"]  if es_real else COLORES["fondo_medio"]
    color_txt = "#3B6D11"              if es_real else "#854F0B"
    icono     = "● "

    ts = ds.get("timestamp", "")
    hora = ts[11:16] if len(ts) >= 16 else ""

    return [html.Div(
        f"{icono}{n_real}/{n_total} indicadores con dato actual"
        + (f"  —  {hora}" if hora else ""),
        style={
            "fontSize": "11px", "fontWeight": "500",
            "color": color_txt,
            "backgroundColor": color_bg,
            "border": f"0.5px solid {color_txt}40",
            "borderRadius": "999px", "padding": "4px 12px",
            "whiteSpace": "nowrap",
        },
    )]


# ── Z1. Mapa agropecuario por zonas ─────────────────────────
@app.callback(
    Output("panel-mapa", "children"),
    Input("store-sitrep", "data"),
    State("empresa-selector", "value"),
)
def actualizar_mapa(data, empresa_id):
    fig = go.Figure()

    lats     = [z["lat"]     for z in ZONAS_AGRO_MAPA]
    lons     = [z["lon"]     for z in ZONAS_AGRO_MAPA]
    colores  = [z["color"]   for z in ZONAS_AGRO_MAPA]
    sizes    = [z["size"]    for z in ZONAS_AGRO_MAPA]
    textos   = [
        f"<b>{z['nombre']}</b><br>"
        f"Cultivo: {z['cultivo']}<br>"
        f"Aptitud: {z['aptitud']}<br>"
        + (f"Flete a Rosario: ${z['flete_ars_tn']:,}/tn" if z['flete_ars_tn'] > 0 else "Puerto de referencia")
        for z in ZONAS_AGRO_MAPA
    ]

    # Empresa activa
    emp = EMPRESAS.get(empresa_id, {})
    emp_lat = emp.get("lat")
    emp_lon = emp.get("lon")
    emp_label = emp.get("label", "")

    # Zonas
    fig.add_trace(go.Scattermapbox(
        lat=lats, lon=lons,
        mode="markers",
        marker=dict(size=sizes, color=colores, opacity=0.82),
        hovertext=textos,
        hoverinfo="text",
        name="Zonas",
    ))

    # Empresa activa destacada
    if emp_lat and emp_lon:
        fig.add_trace(go.Scattermapbox(
            lat=[emp_lat], lon=[emp_lon],
            mode="markers+text",
            marker=dict(size=16, color="#378ADD",
                        symbol="star"),
            text=[emp_label.split()[0]],
            textposition="top right",
            textfont=dict(size=10, color="#378ADD"),
            hovertext=[f"<b>{emp_label}</b>"],
            hoverinfo="text",
            name="Empresa",
        ))

    fig.update_layout(
        mapbox=dict(
            style="open-street-map",
            center=dict(lat=-33.5, lon=-62.0),
            zoom=3.8,
        ),
        margin=dict(l=0, r=0, t=0, b=0),
        height=230,
        paper_bgcolor="rgba(0,0,0,0)",
        showlegend=False,
        hoverlabel=dict(bgcolor="#0D1B2A", bordercolor=COLORES["borde"],
                        font=dict(size=11, color="#E8E6E0", family="system-ui")),
    )

    # Leyenda compacta
    leyenda = html.Div(
        style={"display": "flex", "gap": "12px", "marginTop": "6px",
               "flexWrap": "wrap"},
        children=[
            html.Div(style={"display": "flex", "alignItems": "center", "gap": "4px"},
                     children=[
                         html.Div(style={"width": "8px", "height": "8px",
                                         "borderRadius": "50%", "backgroundColor": "#639922"}),
                         html.Div("Alta aptitud", style={"fontSize": "10px",
                                                          "color": COLORES["texto2"]}),
                     ]),
            html.Div(style={"display": "flex", "alignItems": "center", "gap": "4px"},
                     children=[
                         html.Div(style={"width": "8px", "height": "8px",
                                         "borderRadius": "50%", "backgroundColor": "#BA7517"}),
                         html.Div("Media aptitud", style={"fontSize": "10px",
                                                           "color": COLORES["texto2"]}),
                     ]),
            html.Div(style={"display": "flex", "alignItems": "center", "gap": "4px"},
                     children=[
                         html.Div(style={"width": "8px", "height": "8px",
                                         "borderRadius": "50%", "backgroundColor": "#D85A30"}),
                         html.Div("Baja aptitud", style={"fontSize": "10px",
                                                          "color": COLORES["texto2"]}),
                     ]),
            html.Div(style={"display": "flex", "alignItems": "center", "gap": "4px"},
                     children=[
                         html.Div(style={"width": "8px", "height": "8px",
                                         "borderRadius": "50%", "backgroundColor": "#378ADD"}),
                         html.Div("Puerto Rosario", style={"fontSize": "10px",
                                                            "color": COLORES["texto2"]}),
                     ]),
        ]
    )

    label = html.Div("Zonas agrícolas · aptitud de suelo · flete a Rosario", style={
        "fontSize": "10px", "fontWeight": "500",
        "color": COLORES["texto2"], "textTransform": "uppercase",
        "letterSpacing": "0.08em", "marginBottom": "4px",
    })

    return [label, dcc.Graph(figure=fig, config={"displayModeBar": False}), leyenda]


# ── Z1. Score grande ────────────────────────────────────────
@app.callback(Output("panel-score", "children"), Input("store-sitrep", "data"))
def actualizar_score(data):
    if not data:
        return []
    sin_score = data["score_global"] is None
    score  = 0 if sin_score else int(data["score_global"] * 100)
    nivel  = data["nivel_global"]
    color  = COLORES[nivel]
    fondo  = COLORES[f"fondo_{nivel.lower()}"]
    # Usar zona_label en lugar del nombre de empresa
    label_display = data.get("zona_label") or data.get("contexto_label") or \
                    data.get("empresa", "").split(" ")[0]

    barra_pct = score
    return [
        html.Div(label_display, style={
            "fontSize": "11px", "color": COLORES["texto2"],
            "fontWeight": "500", "textTransform": "uppercase",
            "letterSpacing": "0.05em", "marginBottom": "8px",
        }),
        html.Div("N/D" if sin_score else str(score), style={
            "fontSize": "64px", "fontWeight": "600",
            "color": color, "lineHeight": "1", "marginBottom": "2px",
        }),
        html.Div("/100", style={
            "fontSize": "13px", "color": COLORES["texto2"], "marginBottom": "12px",
        }),
        html.Div(style={
            "height": "6px", "borderRadius": "3px",
            "backgroundColor": COLORES["borde"], "marginBottom": "10px",
        }, children=[
            html.Div(style={
                "width": f"{barra_pct}%", "height": "100%",
                "borderRadius": "3px", "backgroundColor": color,
            })
        ]),
        html.Div(nivel.replace("_", " "), style={
            "display": "inline-block",
            "backgroundColor": fondo,
            "color": color,
            "fontSize": "11px", "fontWeight": "500",
            "padding": "3px 12px", "borderRadius": "999px",
        }),
    ]


# ── Z2. Párrafo de situación ─────────────────────────────────
@app.callback(Output("panel-situacion", "children"), Input("store-sitrep", "data"))
def actualizar_situacion(data):
    if not data:
        return []

    nivel   = data["nivel_global"]
    riesgos = _evaluados(data)
    total   = len(data["riesgos"])
    # Usar zona_label en lugar del nombre de empresa
    empresa = data.get("zona_label") or data.get("contexto_label") or data.get("empresa", "La zona seleccionada")

    if data["score_global"] is None:
        return [html.Div(
            f"{empresa}: datos insuficientes para calcular el riesgo "
            f"({len(riesgos)} de {total} riesgos con datos).",
            style={"fontSize": "13px", "color": COLORES["texto"],
                   "borderLeft": f"3px solid {COLORES['SIN_DATOS']}",
                   "paddingLeft": "14px"})]
    score = int(data["score_global"] * 100)

    criticos = [r for r in riesgos if r["nivel"] == "CRITICO"]
    altos    = [r for r in riesgos if r["nivel"] == "ALTO"]

    # Categoría con mayor score acumulado
    cat_score: dict[str, float] = {}
    for r in riesgos:
        cat_score[r["categoria"]] = cat_score.get(r["categoria"], 0) + r["score"]
    top_cat = max(cat_score, key=cat_score.get) if cat_score else "operacional"

    # Construir el párrafo
    partes = []

    # Frase 1: estado general
    if nivel == "CRITICO":
        partes.append(f"{empresa} opera en estado CRÍTICO ({score}/100). Se requiere acción inmediata.")
    elif nivel == "ALTO":
        partes.append(f"{empresa} opera con riesgo ALTO ({score}/100). Revisión de contingencias necesaria.")
    elif nivel == "MEDIO":
        partes.append(f"{empresa} opera dentro de parámetros de alerta ({score}/100). Monitoreo activo.")
    else:
        partes.append(f"{empresa} opera en condiciones normales ({score}/100).")

    # Frase 2: dónde está el foco
    if criticos:
        nombres = " y ".join(r["nombre"] for r in criticos[:2])
        partes.append(f"Foco crítico en {nombres}.")
    elif altos:
        nombres = " y ".join(r["nombre"] for r in altos[:2])
        partes.append(f"Atención elevada en {nombres}.")

    # Frase 3: factor dominante
    partes.append(
        f"El factor {top_cat} concentra el mayor peso de riesgo ({int(cat_score.get(top_cat,0)*100/max(sum(cat_score.values()),1))}% del total)."
    )

    # Frase 4: acción recomendada
    if nivel in ("CRITICO", "ALTO"):
        partes.append("Acción recomendada: activar protocolo de respuesta y escalar a supervisión.")
    elif nivel == "MEDIO":
        partes.append("Acción recomendada: reforzar monitoreo de indicadores leading.")
    else:
        partes.append("Continuar con monitoreo de rutina.")

    if len(riesgos) < total:
        partes.append(f"Score parcial: {len(riesgos)} de {total} riesgos tienen datos.")

    texto = "  ".join(partes)
    color_borde = COLORES[nivel]
    color_fondo = COLORES[f"fondo_{nivel.lower()}"]

    return [html.Div(style={
        "borderLeft": f"3px solid {color_borde}",
        "paddingLeft": "14px",
        "display": "flex", "flexDirection": "column", "gap": "2px",
    }, children=[
        html.Div("Situación operacional", style={
            "fontSize": "10px", "fontWeight": "500", "color": COLORES["texto2"],
            "textTransform": "uppercase", "letterSpacing": "0.06em",
            "marginBottom": "4px",
        }),
        html.Div(texto, style={
            "fontSize": "13px", "lineHeight": "1.7", "color": COLORES["texto"],
        }),
    ])]


# ── Z3. Toggle zona análisis ─────────────────────────────────
@app.callback(
    Output("zona3-contenido", "style"),
    Output("btn-zona3", "children"),
    Input("btn-zona3", "n_clicks"),
    prevent_initial_call=True,
)
def toggle_zona3(n_clicks):
    abierta = (n_clicks or 0) % 2 == 1
    estilo = {"display": "block"} if abierta else {"display": "none"}
    texto  = "▲  Ocultar análisis" if abierta else "▼  Ver análisis completo"
    return estilo, texto


# ── Global. Precios CBOT ────────────────────────────────────
@app.callback(
    Output("panel-global-precios", "children"),
    Output("global-timestamp",     "children"),
    Input("auto-refresh",          "n_intervals"),
    Input("btn-analizar",          "n_clicks"),
)
def actualizar_global_precios(_i, _c):
    if not GLOBAL_DISPONIBLE:
        return [_lbl("Precios globales"),
                html.Div("No disponible", style={"fontSize": "12px",
                                                  "color": COLORES["texto2"]})], ""
    try:
        precios = _conector_global.precios_globales_cbot()
    except Exception as e:
        log.warning(f"Panel global precios error: {e}")
        return [], ""

    ts = precios.get("timestamp", "")
    try:
        ts_label = f"Actualizado {datetime.fromisoformat(ts).strftime('%H:%M')}"
    except Exception:
        ts_label = ""

    granos = [
        ("soja",  "Soja Chicago"),
        ("maiz",  "Maíz Chicago"),
        ("trigo", "Trigo Chicago"),
        ("wti",   "Petróleo WTI"),
        ("brent", "Petróleo Brent"),
    ]
    filas = []
    for clave, nombre in granos:
        p = precios.get(clave)
        if not p:
            continue
        filas.append(html.Div(style={
            "display": "flex", "alignItems": "center",
            "justifyContent": "space-between",
            "padding": "8px 0",
            "borderBottom": f"0.5px solid {COLORES['borde']}",
        }, children=[
            html.Div(nombre, style={"fontSize": "12px", "color": COLORES["texto"],
                                    "fontWeight": "500"}),
            html.Div(style={"display": "flex", "alignItems": "center", "gap": "10px"},
                     children=[
                html.Div(f"USD {p['precio']:,.2f}", style={
                    "fontSize": "13px", "fontWeight": "600", "color": COLORES["texto"],
                }),
                html.Div("s/var." if p.get("sin_variacion") else
                         f"{p['tendencia']} {p['cambio_pct']:+.1f}%", style={
                    "fontSize": "11px", "fontWeight": "500",
                    "color": p["color"], "minWidth": "60px", "textAlign": "right",
                }),
            ]),
        ]))

    # Ratio soja/maíz
    if not filas:
        return [_lbl("Precios CBOT Chicago"),
                html.Div("Sin datos en este momento.",
                         style={"fontSize": "12px", "color": COLORES["texto2"]})], ts_label

    soja_p = precios.get("soja", {}).get("precio", 0)
    maiz_p = precios.get("maiz", {}).get("precio", 0)
    ratio_div = []
    if soja_p and maiz_p:
        ratio = round(soja_p / maiz_p, 2)
        color_ratio = COLORES["BAJO"] if ratio > 2.3 else COLORES["MEDIO"]
        ratio_div = [html.Div(style={
            "marginTop": "10px", "padding": "8px 10px",
            "backgroundColor": COLORES["fondo"],
            "borderRadius": "6px", "display": "flex",
            "justifyContent": "space-between", "alignItems": "center",
        }, children=[
            html.Div("Relación soja / maíz", style={
                "fontSize": "11px", "color": COLORES["texto2"]}),
            html.Div(f"{ratio}x", style={
                "fontSize": "13px", "fontWeight": "600", "color": color_ratio}),
        ])]

    return [
        _lbl("Precios CBOT Chicago — variación diaria"),
        *filas,
        *ratio_div,
        html.Div("Fuente: Yahoo Finance / CBOT", style={
            "fontSize": "10px", "color": COLORES["texto2"], "marginTop": "8px",
        }),
    ], ts_label


# ── Global. Señales de mercado ───────────────────────────────
@app.callback(
    Output("panel-global-señales", "children"),
    Input("auto-refresh",          "n_intervals"),
    Input("btn-analizar",          "n_clicks"),
)
def actualizar_global_señales(_i, _c):
    if not GLOBAL_DISPONIBLE:
        return []
    try:
        señales = _conector_global.señales_mercado_mundial()
    except Exception as e:
        log.warning(f"Panel global señales error: {e}")
        return []

    if not señales:
        return [_lbl("Señales de mercado mundial"),
                html.Div("Sin señales relevantes en este momento.",
                         style={"fontSize": "12px", "color": COLORES["texto2"]})]

    impacto_color = {"ALTO": COLORES["CRITICO"], "MEDIO": COLORES["MEDIO"],
                     "BAJO": COLORES["BAJO"]}
    items = []
    for s in señales[:6]:
        color = s.get("color", COLORES["azul"])
        badge_c = impacto_color.get(s.get("impacto", "MEDIO"), COLORES["MEDIO"])
        items.append(html.Div(style={
            "padding": "10px 0",
            "borderBottom": f"0.5px solid {COLORES['borde']}",
        }, children=[
            html.Div(style={
                "display": "flex", "alignItems": "center",
                "gap": "8px", "marginBottom": "4px",
            }, children=[
                html.Div(style={"width": "8px", "height": "8px",
                                "borderRadius": "50%", "backgroundColor": color,
                                "flexShrink": "0"}),
                html.Div(s["titulo"], style={"fontSize": "12px", "fontWeight": "600",
                                             "color": COLORES["texto"], "flex": "1"}),
                html.Div(s.get("categoria", ""), style={
                    "fontSize": "9px", "color": COLORES["texto2"],
                    "border": f"0.5px solid {COLORES['borde']}",
                    "borderRadius": "4px", "padding": "1px 6px",
                }),
                html.Div(s.get("impacto", ""), style={
                    "fontSize": "9px", "fontWeight": "500", "color": badge_c,
                    "border": f"0.5px solid {badge_c}",
                    "borderRadius": "4px", "padding": "1px 6px",
                }),
            ]),
            html.Div(s["descripcion"], style={
                "fontSize": "11px", "color": COLORES["texto2"],
                "lineHeight": "1.5", "paddingLeft": "16px",
            }),
        ]))

    return [_lbl("Señales de mercado mundial"), *items]


# ── Rótulos de fuente (año/campaña reales, nunca fijos) ─────
def _rotulo_fuente_fao(ranking: list) -> str:
    """Año real de FAOSTAT, o aviso si se muestra la tabla estática de referencia."""
    fila = ranking[0] if ranking else {}
    año = fila.get("año")
    if fila.get("referencia") or not año:
        return "Fuente: tabla de referencia estática (FAOSTAT no disponible)"
    return f"Fuente: FAOSTAT · producción {año}"


def _rotulo_fuente_usda(usda: dict) -> str:
    """Campaña real del marketYear de USDA PSD, o aviso si son valores de referencia."""
    campaña = usda.get("campaña")
    if usda.get("referencia") or not campaña:
        motivo = str(usda.get("fuente", "")).replace("referencia — ", "")
        return f"Fuente: USDA PSD sin datos ({motivo or 'no disponible'})"
    return f"Fuente: USDA PSD · campaña {campaña}"


# ── Global. Ranking productores ──────────────────────────────
@app.callback(
    Output("panel-global-ranking", "children"),
    Input("auto-refresh",          "n_intervals"),
)
def actualizar_global_ranking(_i):
    if not GLOBAL_DISPONIBLE:
        return []
    try:
        ranking = _conector_global.ranking_productores("soja")
    except Exception as e:
        log.warning(f"Panel ranking error: {e}")
        return []

    filas = []
    for r in ranking[:10]:
        es_arg = r.get("es_argentina", False)
        filas.append(html.Div(style={
            "display": "flex", "alignItems": "center", "gap": "10px",
            "padding": "6px 8px", "borderRadius": "6px", "marginBottom": "2px",
            "backgroundColor": COLORES["fondo_bajo"] if es_arg else COLORES["fondo"],
        }, children=[
            html.Div(f"#{r['posicion']}", style={
                "fontSize": "11px", "fontWeight": "600", "minWidth": "24px",
                "color": COLORES["BAJO"] if es_arg else COLORES["texto2"],
            }),
            html.Div(r["pais"], style={
                "fontSize": "12px", "flex": "1",
                "color": COLORES["BAJO"] if es_arg else COLORES["texto"],
                "fontWeight": "600" if es_arg else "400",
            }),
            html.Div(f"{r['produccion_mm']} MM tn", style={
                "fontSize": "11px", "color": COLORES["texto2"],
                "minWidth": "80px", "textAlign": "right",
            }),
            html.Div(f"{r['pct_global']}%", style={
                "fontSize": "11px", "fontWeight": "500", "minWidth": "40px",
                "textAlign": "right",
                "color": COLORES["BAJO"] if es_arg else COLORES["texto2"],
            }),
        ]))

    return [
        _lbl("Top 10 productores mundiales — Soja"),
        *filas,
        html.Div(_rotulo_fuente_fao(ranking), style={
            "fontSize": "10px", "color": COLORES["texto2"], "marginTop": "8px",
        }),
    ]


# ── Global. USDA stocks ──────────────────────────────────────
@app.callback(
    Output("panel-global-usda", "children"),
    Input("auto-refresh",       "n_intervals"),
)
def actualizar_global_usda(_i):
    if not GLOBAL_DISPONIBLE:
        return []
    try:
        usda      = _conector_global.oferta_demanda_usda("soja")
        usda_maiz = _conector_global.oferta_demanda_usda("maiz")
        usda_trigo = _conector_global.oferta_demanda_usda("trigo")
    except Exception as e:
        log.warning(f"Panel USDA error: {e}")
        return []

    color_señal = usda.get("señal_color", COLORES["MEDIO"])
    señal       = usda.get("señal_stocks") or "N/D"
    desc        = usda.get("señal_desc", "")

    def _stat(label, valor, unidad="MM tn"):
        return html.Div(style={
            "display": "flex", "justifyContent": "space-between",
            "alignItems": "center", "padding": "7px 0",
            "borderBottom": f"0.5px solid {COLORES['borde']}",
        }, children=[
            html.Div(label, style={"fontSize": "12px", "color": COLORES["texto2"]}),
            html.Div(f"{valor} {unidad}" if valor not in ("N/D", None) else "N/D",
                     style={"fontSize": "12px", "fontWeight": "600",
                            "color": COLORES["texto"]}),
        ])

    return [
        _lbl("Oferta y demanda mundial — Soja · Maíz · Trigo"),
        html.Div(style={
            "backgroundColor": COLORES["fondo_medio"],
            "border": f"1px solid {color_señal}",
            "borderRadius": "8px", "padding": "10px 14px", "marginBottom": "12px",
        }, children=[
            html.Div(f"Stocks soja: {señal}", style={
                "fontSize": "12px", "fontWeight": "600",
                "color": color_señal, "marginBottom": "4px",
            }),
            html.Div(desc, style={
                "fontSize": "11px", "color": COLORES["texto2"], "lineHeight": "1.5",
            }),
        ]),
        _stat("Producción global soja",  usda.get("produccion_global_mm_tn", "N/D")),
        _stat("Stocks finales soja",     usda.get("stocks_finales_mm_tn", "N/D")),
        _stat("Ratio stocks/uso soja",   usda.get("ratio_stocks_uso_pct", "N/D"), "%"),
        _stat("Producción global maíz",  usda_maiz.get("produccion_global_mm_tn", "N/D")),
        _stat("Producción global trigo", usda_trigo.get("produccion_global_mm_tn", "N/D")),
        html.Div(_rotulo_fuente_usda(usda), style={
            "fontSize": "10px", "color": COLORES["texto2"], "marginTop": "8px",
        }),
    ]


# ── Sincronizar zona + cultivo → panel agro ─────────────────
@app.callback(
    Output("panel-agro-decision",  "children"),
    Output("zona-agro-wrapper",    "style"),
    Input("zona-selector",         "value"),
    Input("cultivo-selector",      "value"),
    Input("campaña-selector",      "value"),
    Input("btn-analizar",          "n_clicks"),
    Input("store-sitrep",          "data"),
    Input("man-soja",              "value"),
    Input("man-maiz",              "value"),
    Input("man-trigo",             "value"),
    Input("man-tc",                "value"),
    Input("man-gasoil",            "value"),
    Input("man-lluvia",            "value"),
    Input("man-flete",             "value"),
    Input("man-ret-soja",          "value"),
    Input("man-ret-maiz",          "value"),
    Input("man-ret-trigo",         "value"),
    Input("man-ret-girasol",       "value"),
)
def actualizar_panel_agro_macro(zona, cultivo, campaña, _clicks, _sitrep,
                                m_soja, m_maiz, m_trigo, m_tc, m_gasoil, m_lluvia, m_flete,
                                r_soja, r_maiz, r_trigo, r_girasol):
    visible = {"marginBottom": "14px"}

    if not AGRO_DISPONIBLE:
        return [], {"display": "none"}

    # Coordenadas por zona
    coords_zona = {
        "pampa_humeda":    (-33.0, -61.0),
        "cordoba_sur":     (-33.5, -63.5),
        "santa_fe_centro": (-31.5, -61.5),
        "entre_rios":      (-32.0, -58.5),
        "buenos_aires_n":  (-35.0, -60.0),
        "la_pampa":        (-36.5, -64.5),
        "chaco":           (-27.0, -61.0),
    }
    lat, lon = coords_zona.get(zona or "pampa_humeda", (-33.0, -61.0))
    cultivo  = cultivo or "soja"
    zona     = zona    or "pampa_humeda"

    try:
        manuales = {
            "soja_rosario_usd_tn":    m_soja,
            "maiz_rosario_usd_tn":    m_maiz,
            "trigo_rosario_usd_tn":   m_trigo,
            "usd_oficial_ars":        m_tc,
            "gasoil_ars_litro":       m_gasoil,
            "lluvia_acumulada_7d_mm": m_lluvia,
            "flete_ars_tn":           m_flete,
            "ret_soja_pct":           r_soja,
            "ret_maiz_pct":           r_maiz,
            "ret_trigo_pct":          r_trigo,
            "ret_girasol_pct":        r_girasol,
        }
        snap     = _conector_agro.snapshot_agro(lat, lon, zona, manuales=manuales)
        decision = _conector_agro.score_decision_venta(snap, grano=cultivo, zona=zona)
    except Exception as e:
        log.warning(f"Panel agro macro error: {e}")
        return [_lbl("Decisión agropecuaria"),
                html.Div("Datos no disponibles temporalmente.",
                         style={"fontSize": "12px", "color": COLORES["texto2"]})], visible

    score         = decision["score"]
    recomendacion = decision["recomendacion"]
    descripcion   = decision["descripcion"]
    factores      = decision["factores"]
    clima         = snap.get("clima", {})
    precios       = snap.get("precios", {})
    tc            = snap.get("tipo_cambio", {})
    logistica     = snap.get("logistica", {})

    color_rec = {"VENDER": COLORES["BAJO"], "ESPERAR": COLORES["MEDIO"],
                 "ATENCION": COLORES["CRITICO"],
                 "SIN DATOS": COLORES["texto2"], "PRELIMINAR": COLORES["texto2"]}.get(recomendacion, COLORES["MEDIO"])
    fondo_rec = {"VENDER": COLORES["fondo_bajo"], "ESPERAR": COLORES["fondo_medio"],
                 "ATENCION": COLORES["fondo_critico"],
                 "SIN DATOS": COLORES["fondo"], "PRELIMINAR": COLORES["fondo"]}.get(recomendacion, COLORES["fondo_medio"])

    # Etiquetas legibles
    zona_labels = {
        "pampa_humeda": "Pampa Húmeda", "cordoba_sur": "Córdoba Sur",
        "santa_fe_centro": "Santa Fe Centro", "entre_rios": "Entre Ríos",
        "buenos_aires_n": "Buenos Aires Norte", "la_pampa": "La Pampa",
        "chaco": "Chaco / NOA",
    }
    cultivo_labels = {"soja": "Soja", "maiz": "Maíz", "trigo": "Trigo", "girasol": "Girasol"}
    campaña_labels = CAMPANIA_LABELS

    subtitulo = (f"{cultivo_labels.get(cultivo, cultivo)} · "
                 f"{zona_labels.get(zona, zona)} · "
                 f"Campaña {campaña_labels.get(campaña, campaña)}")

    # Sin cobertura suficiente no se normaliza a 100: "100/100" con la mitad de
    # los factores sin datos se lee como certeza
    parcial = recomendacion in ("PRELIMINAR", "SIN DATOS")
    numero = decision.get("puntos_obtenidos", 0) if parcial else score
    escala = (f"de {decision.get('cobertura_pts', 0)} puntos evaluados"
              if parcial else "/100")

    # ── Cabecera ──────────────────────────────────────────────
    header = html.Div(
        style={"display": "flex", "alignItems": "flex-start",
               "justifyContent": "space-between", "marginBottom": "14px"},
        children=[
            html.Div([
                _lbl(f"Decisión de venta — {subtitulo}"),
                html.Div(style={"display": "flex", "alignItems": "baseline", "gap": "6px"},
                         children=[
                    html.Div(str(numero), style={
                        "fontSize": "52px", "fontWeight": "600",
                        "color": color_rec, "lineHeight": "1",
                    }),
                    html.Div(escala, style={"fontSize": "13px", "color": COLORES["texto2"]}),
                ]),
                html.Div(style={
                    "height": "5px", "borderRadius": "3px",
                    "backgroundColor": COLORES["borde"], "margin": "10px 0",
                }, children=[
                    html.Div(style={"width": f"{numero}%", "height": "100%",
                                    "borderRadius": "3px", "backgroundColor": color_rec})
                ]),
            ]),
            html.Div(recomendacion, style={
                "backgroundColor": fondo_rec, "color": color_rec,
                "fontSize": "13px", "fontWeight": "600",
                "padding": "8px 18px", "borderRadius": "8px",
                "letterSpacing": "0.06em",
                "border": f"1px solid {color_rec}",
                "alignSelf": "flex-start",
            }),
        ]
    )

    desc_div = html.Div(descripcion, style={
        "fontSize": "12px", "color": COLORES["texto2"],
        "lineHeight": "1.6", "marginBottom": "16px",
        "borderLeft": f"2px solid {color_rec}", "paddingLeft": "10px",
    })

    # ── KPIs ─────────────────────────────────────────────────
    # Precio: Rosario (manual o MATBA); si no hay, referencia Chicago rotulada como tal
    precio_ros = precios.get(f"{cultivo}_rosario_usd_tn")
    precio_chi = snap.get("precios_chicago", {}).get(f"{cultivo}_chicago_usd_tn")
    if precio_ros:
        precio_lbl = f"{cultivo_labels.get(cultivo,'Grano')} Rosario"
        precio_val = precio_ros
        precio_origen = precios.get("origen_por_grano", {}).get(cultivo, "en vivo")
    elif precio_chi:
        precio_lbl = f"{cultivo_labels.get(cultivo,'Grano')} Chicago (ref.)"
        precio_val = precio_chi
        precio_origen = "en vivo"
    else:
        precio_lbl = f"{cultivo_labels.get(cultivo,'Grano')} Rosario"
        precio_val, precio_origen = None, "sin dato"

    tc_val   = tc.get("usd_oficial_ars")
    lluvia   = clima.get("lluvia_acumulada_7d_mm")
    heladas  = clima.get("dias_helada_7d")
    ventana  = clima.get("ventana_cosecha_ok")
    gasoil   = logistica.get("gasoil_ars_litro")

    mes     = mes_actual()
    cosecha = estado_cosecha(cultivo, mes, ventana)

    def _fmt(v, plantilla):
        """Formatea un valor o devuelve N/D si no hay dato."""
        return "N/D" if v is None else plantilla.format(v)

    def _kpi(label, valor, color=None, origen=None):
        color_origen = COLORES["MEDIO"] if origen == "manual" else COLORES["texto2"]
        return html.Div(style={
            "backgroundColor": COLORES["fondo"], "borderRadius": "8px",
            "padding": "10px 12px", "flex": "1",
        }, children=[
            html.Div(label, style={
                "fontSize": "10px", "color": COLORES["texto2"],
                "textTransform": "uppercase", "letterSpacing": "0.05em",
                "marginBottom": "4px",
            }),
            html.Div(str(valor), style={
                "fontSize": "15px", "fontWeight": "600",
                "color": color or COLORES["texto"],
            }),
            html.Div(origen or "", style={
                "fontSize": "9px", "color": color_origen, "marginTop": "3px",
                "minHeight": "11px",
            }),
        ])

    kpis = html.Div(style={"display": "flex", "gap": "8px",
                            "marginBottom": "16px", "flexWrap": "wrap"}, children=[
        _kpi(precio_lbl,         _fmt(precio_val, "USD {:,.2f}/tn"), origen=precio_origen),
        _kpi("USD Oficial",      _fmt(tc_val, "${:,.2f}"),
             origen=tc.get("origen", "sin dato")),
        _kpi("Lluvia 7d",        _fmt(lluvia, "{} mm"),
             origen=clima.get("origen_lluvia", "sin dato")),
        _kpi("Gasoil",           _fmt(gasoil, "${:,.0f}/L"),
             origen=logistica.get("origen_gasoil", "sin dato")),
        _kpi("Cosecha",
             cosecha,
             {"Abierta": COLORES["BAJO"], "Cerrada": COLORES["CRITICO"]}.get(cosecha),
             origen=("calendario + clima 7d" if cosecha in ("Abierta", "Cerrada")
                     else "según calendario" if cosecha == "Fuera de época"
                     else "sin dato")),
        _kpi("Heladas 7d",
             _fmt(heladas, "{} días"),
             None if heladas is None else
             (COLORES["CRITICO"] if heladas > 0 else COLORES["BAJO"])),
    ])

    # ── Factores ─────────────────────────────────────────────
    def _fila_factor(f):
        pts_str = f.get("puntos", "")
        try:
            pts_num = int(pts_str.split("/")[0])
            pts_max = int(pts_str.split("/")[1])
            pct_pts = (pts_num / pts_max) * 100
        except Exception:
            pct_pts = 50
        c = (COLORES["BAJO"] if pct_pts >= 70 else
             COLORES["MEDIO"] if pct_pts >= 40 else COLORES["CRITICO"])
        if pts_str in ("N/D", "info"):  # sin dato / informativo: neutro, no ámbar
            c = COLORES["texto2"]
        return html.Div(className="argo-factor", style={
            "display": "flex", "alignItems": "center", "gap": "10px",
            "padding": "8px 0", "borderBottom": f"0.5px solid {COLORES['borde']}",
        }, children=[
            html.Div(style={"width": "8px", "height": "8px", "borderRadius": "50%",
                            "backgroundColor": c, "flexShrink": "0"}),
            html.Div(f["factor"], style={"fontSize": "12px",
                                          "color": COLORES["texto"], "flex": "1"}),
            html.Div(f.get("valor", ""), className="argo-factor-valor", style={"fontSize": "11px",
                                                 "color": COLORES["texto2"],
                                                 "whiteSpace": "nowrap"}),
            html.Div(pts_str, style={"fontSize": "11px", "fontWeight": "600",
                                      "color": c, "whiteSpace": "nowrap",
                                      "minWidth": "40px", "textAlign": "right"}),
        ])

    factores_div = html.Div([
        _lbl("Factores evaluados"),
        *[_fila_factor(f) for f in factores],
    ])

    # ── Alertas ───────────────────────────────────────────────
    alertas = []
    if clima.get("alerta_helada"):
        alertas.append(html.Div(
            f"⚠ Alerta helada — {heladas} días proyectados. Evaluar cobertura.",
            style={"backgroundColor": COLORES["fondo_critico"],
                   "border": f"1px solid {COLORES['CRITICO']}",
                   "borderRadius": "8px", "padding": "10px 14px", "marginTop": "14px",
                   "fontSize": "12px", "color": COLORES["CRITICO"]}
        ))
    elif clima.get("alerta_sequia"):
        alertas.append(html.Div(
            "⚠ Alerta sequía — humedad reducida. Monitorear stress hídrico.",
            style={"backgroundColor": COLORES["fondo_medio"],
                   "border": f"1px solid {COLORES['MEDIO']}",
                   "borderRadius": "8px", "padding": "10px 14px", "marginTop": "14px",
                   "fontSize": "12px", "color": COLORES["MEDIO"]}
        ))

    return [header, desc_div, kpis, _calendario(cultivo, mes, _lbl),
            factores_div, *alertas], visible


def _calendario(cultivo, mes, etiqueta):
    """Grilla de 12 meses: S = siembra, C = cosecha; resalta el mes y el cultivo."""
    nombres = {"soja": "Soja", "maiz": "Maíz", "trigo": "Trigo", "girasol": "Girasol"}
    grilla = {"display": "grid", "gridTemplateColumns": "58px repeat(12, minmax(0, 1fr))",
              "gap": "2px", "alignItems": "center", "marginBottom": "2px"}
    centro = {"fontSize": "10px", "textAlign": "center", "borderRadius": "3px",
              "padding": "3px 0"}

    def _mes(n, texto, color, fondo):
        return html.Div(texto, style={
            **centro, "color": color, "backgroundColor": fondo,
            "border": f"1px solid {COLORES['texto'] if n == mes else 'transparent'}",
        })

    filas = [html.Div(style=grilla, children=[html.Div()] + [
        _mes(n, MESES[n - 1][0].upper(), COLORES["texto2"], "transparent")
        for n in range(1, 13)
    ])]
    for clave in ("trigo", "girasol", "maiz", "soja"):
        elegido = clave == cultivo
        celdas = []
        for n in range(1, 13):
            fase = etapa(clave, n)
            texto, color, fondo = {
                "Siembra":     ("S", COLORES["BAJO"],   COLORES["fondo_bajo"]),
                "Cosecha":     ("C", COLORES["MEDIO"],  COLORES["fondo_medio"]),
                "Desarrollo":  ("·", COLORES["texto2"], COLORES["fondo"]),
                "Sin labores": ("",  COLORES["texto2"], "transparent"),
            }[fase]
            celdas.append(_mes(n, texto, color, fondo))
        filas.append(html.Div(style=grilla, children=[
            html.Div(nombres[clave], style={
                "fontSize": "11px", "fontWeight": "700" if elegido else "400",
                "color": COLORES["texto"] if elegido else COLORES["texto2"]}),
            *celdas,
        ]))

    c = CALENDARIO[cultivo]
    fase = etapa(cultivo, mes)
    hoy = {"Siembra": "época de siembra", "Cosecha": "época de cosecha",
           "Desarrollo": "cultivo en desarrollo",
           "Sin labores": "sin siembra ni cosecha"}[fase]
    return html.Div(id="sec-calendario", style={"marginBottom": "16px"}, children=[
        etiqueta("Calendario de siembra y cosecha"),
        html.Div(f"{nombres[cultivo]} en {MESES[mes - 1]}: {hoy}.",
                 style={"fontSize": "12px", "fontWeight": "600", "color": COLORES["texto"]}),
        html.Div(f"Siembra: {c['estacion_siembra']}. Cosecha: {c['estacion_cosecha']}.",
                 style={"fontSize": "11px", "color": COLORES["texto2"],
                        "marginBottom": "8px"}),
        *filas,
        html.Div(["S siembra · C cosecha · punto: desarrollo. Las fechas varían por zona "
                  "y año. Fuente: ",
                  html.A(FUENTE, href=URL_CALENDARIO, target="_blank",
                         style={"color": COLORES["texto2"]})],
                 style={"fontSize": "9px", "color": COLORES["texto2"], "marginTop": "4px"}),
    ])


@app.callback(
    [Output("margen-titulo", "children")]
    + [Output(f"margen-bloque-{c}", "style") for c in _CULTIVOS_MARGEN],
    Input("cultivo-selector", "value"),
)
def mostrar_margen_del_cultivo(cultivo):
    cultivo = cultivo or "soja"
    nombre = {"soja": "Soja", "maiz": "Maíz", "trigo": "Trigo", "girasol": "Girasol"}[cultivo]
    return [_lbl(f"Margen por hectárea — {nombre}")] + [
        {} if c == cultivo else {"display": "none"} for c in _CULTIVOS_MARGEN]


def _vista_margen(r):
    if "error" in r:
        return html.Div(r["error"], style={"fontSize": "11px", "color": COLORES["texto2"]})

    def _dato(etiqueta, valor, color=None):
        return html.Div(style={"backgroundColor": COLORES["fondo"], "borderRadius": "8px",
                               "padding": "8px 10px"}, children=[
            html.Div(etiqueta, style={"fontSize": "10px", "color": COLORES["texto2"]}),
            html.Div(valor, style={"fontSize": "15px", "fontWeight": "600",
                                   "color": color or COLORES["texto"]}),
        ])

    color = COLORES["BAJO"] if r["margen_ha"] > 0 else COLORES["CRITICO"]
    rinde = r["rinde_indiferencia_qq"]
    nota = "Antes de impuestos y gastos financieros."
    if r["no_incluido"]:
        nota = f"No incluye {', '.join(r['no_incluido'])}. " + nota
    return html.Div([
        html.Div(style={"display": "grid", "gap": "8px",
                        "gridTemplateColumns": "repeat(auto-fill, minmax(140px, 1fr))"},
                 children=[
            _dato("Margen por ha", f"USD {r['margen_ha']:,.0f}", color),
            _dato("Retorno sobre costo",
                  "N/D" if r["retorno_pct"] is None else f"{r['retorno_pct']} %", color),
            _dato("Precio mínimo", f"USD {r['precio_indiferencia']:,.0f}/tn"),
            _dato("Rinde mínimo", "No se alcanza" if rinde is None else f"{rinde} qq/ha"),
            _dato("Ingreso por ha", f"USD {r['ingreso_ha']:,.0f}"),
            _dato("Costo por ha", f"USD {r['costo_ha']:,.0f}"),
        ]),
        html.Div(nota, style={"fontSize": "10px", "color": COLORES["texto2"],
                              "marginTop": "8px"}),
    ])


def _registrar_margen(cultivo):
    @app.callback(
        Output(f"margen-resultado-{cultivo}", "children"),
        [Input(f"margen-{cultivo}-{c[0]}", "value") for c in _CAMPOS_MARGEN],
    )
    def _calcular(*valores):
        return _vista_margen(calcular_margen(*valores))


for _c in _CULTIVOS_MARGEN:
    _registrar_margen(_c)


@app.callback(
    Output("comp-resultado", "children"),
    [Input(f"margen-{c}-{campo[0]}", "value")
     for c in _CULTIVOS_MARGEN for campo in _CAMPOS_MARGEN],
    Input("comp-precio", "value"), Input("comp-rinde", "value"),
)
def mostrar_comparador(*args):
    *valores, var_precio, var_rinde = args
    n = len(_CAMPOS_MARGEN)
    por_cultivo = {c: valores[i * n:(i + 1) * n] for i, c in enumerate(_CULTIVOS_MARGEN)}
    ranking, faltan = comparar_cultivos(por_cultivo, var_precio or 0, var_rinde or 0)
    gris = {"fontSize": "11px", "color": COLORES["texto2"]}
    if not ranking:
        return html.Div("Completá rinde, precio y costos directos de al menos dos cultivos.",
                        style=gris)

    mes = mes_actual()
    filas = []
    for puesto, r in enumerate(ranking, 1):
        color = COLORES["BAJO"] if r["margen_ha"] > 0 else COLORES["CRITICO"]
        rinde = r["rinde_indiferencia_qq"]
        detalle = (f"Retorno {r['retorno_pct']} % · " if r["retorno_pct"] is not None else "")
        detalle += f"precio mín. USD {r['precio_indiferencia']:,.0f}/tn · rinde mín. "
        detalle += "no se alcanza" if rinde is None else f"{rinde} qq/ha"
        if r["no_incluido"]:
            detalle += f" · sin {', '.join(r['no_incluido'])}"
        filas.append(html.Div(style={
            "backgroundColor": COLORES["fondo"], "borderRadius": "8px",
            "padding": "8px 10px", "marginBottom": "6px"}, children=[
            html.Div(style={"display": "flex", "justifyContent": "space-between",
                            "gap": "8px"}, children=[
                html.Span(f"{puesto}. {_NOMBRES_CULTIVO[r['cultivo']]}", style={
                    "fontSize": "13px", "fontWeight": "700", "color": COLORES["texto"]}),
                html.Span(f"USD {r['margen_ha']:,.0f}/ha", style={
                    "fontSize": "15px", "fontWeight": "700", "color": color}),
            ]),
            html.Div(detalle, style=gris),
            html.Div(proxima_siembra(r["cultivo"], mes).capitalize(), style=gris),
        ]))

    if len(ranking) < 2:
        resumen = "Completá otro cultivo para comparar."
    elif ranking[0]["margen_ha"] <= 0:
        resumen = "Con estos números, ningún cultivo deja margen."
    elif ranking[0]["margen_ha"] == ranking[1]["margen_ha"]:
        resumen = "Los dos primeros quedan empatados."
    else:
        dif = ranking[0]["margen_ha"] - ranking[1]["margen_ha"]
        resumen = (f"{_NOMBRES_CULTIVO[ranking[0]['cultivo']]} deja el mayor margen: "
                   f"USD {dif:,.0f}/ha más que {_NOMBRES_CULTIVO[ranking[1]['cultivo']]}.")

    notas = "Por campaña, antes de impuestos y gastos financieros. " \
            "No considera rotación, suelo ni agua."
    if faltan:
        notas = f"Sin datos: {', '.join(_NOMBRES_CULTIVO[c] for c in faltan)}. " + notas
    return [html.Div(resumen, style={"fontSize": "13px", "color": COLORES["texto"],
                                     "marginBottom": "8px"}),
            *filas, html.Div(notas, style={**gris, "fontSize": "10px"})]


@app.callback(
    Output("cultivo-selector", "value"),
    [Input(f"comp-cargar-{c}", "n_clicks") for c in _CULTIVOS_MARGEN],
    prevent_initial_call=True,
)
def elegir_cultivo_desde_comparador(*_clicks):
    return dash.ctx.triggered_id.replace("comp-cargar-", "")


@app.callback(
    Output("peso-resultado", "children"),
    Input("peso-config", "value"), Input("peso-tara", "value"),
    Input("peso-carga", "value"),
)
def mostrar_peso(config, tara, carga):
    r = controlar_peso(config, tara, carga)
    if "error" in r:
        return html.Div(r["error"], style={"fontSize": "11px", "color": COLORES["texto2"]})
    lineas = [html.Div(f"Podés cargar hasta {r['carga_maxima_t']:g} t "
                       f"(máximo total {r['maximo_t']:g} t).",
                       style={"fontSize": "12px", "color": COLORES["texto"]})]
    if r["estado"]:
        color = {"DENTRO DEL LÍMITE": COLORES["BAJO"], "EN TOLERANCIA": COLORES["MEDIO"],
                 "EXCEDIDO": COLORES["CRITICO"]}[r["estado"]]
        extra = {"EN TOLERANCIA": " · pasa solo por la tolerancia de 500 kg",
                 "EXCEDIDO": f" · sobran {r['exceso_t'] or 0:g} t"}.get(r["estado"], "")
        lineas.insert(0, html.Div(f"{r['estado']}: {r['total_t']:g} t{extra}",
                                  style={"fontSize": "14px", "fontWeight": "700",
                                         "color": color, "marginBottom": "4px"}))
    return lineas


# ── Accesos rápidos según el cultivo elegido ────────────────
@app.callback(Output("atajos", "children"), Input("cultivo-selector", "value"))
def mostrar_atajos(cultivo):
    cultivo = cultivo or "soja"
    nombre = {"soja": "Soja", "maiz": "Maíz", "trigo": "Trigo", "girasol": "Girasol"}[cultivo]
    mes = mes_actual()
    hoy = {"Siembra": "época de siembra", "Cosecha": "época de cosecha",
           "Desarrollo": "cultivo en desarrollo",
           "Sin labores": "sin siembra ni cosecha"}[etapa(cultivo, mes)]

    def _boton(texto, destino):
        return html.A(texto, href=f"#{destino}", style={
            "fontSize": "12px", "textDecoration": "none", "color": COLORES["texto"],
            "border": f"1px solid {COLORES['borde']}", "borderRadius": "16px",
            "padding": "6px 12px", "whiteSpace": "nowrap"})

    return [
        html.Div(f"{nombre} en {MESES[mes - 1]}: {hoy}",
                 style={"fontSize": "13px", "fontWeight": "700",
                        "color": COLORES["texto"], "marginBottom": "8px"}),
        html.Div(style={"display": "flex", "gap": "6px", "flexWrap": "wrap"}, children=[
            _boton("Calendario", "sec-calendario"),
            _boton("Venta", "zona-agro-wrapper"),
            _boton("Logística", "sec-logistica"),
            _boton("Margen", "sec-margen"),
            _boton("Comparar cultivos", "sec-comparador"),
            _boton("Peso camión", "sec-peso"),
        ]),
    ]


# ── Valores manuales: cargar y guardar en el servidor ─────────
@app.callback(
    [Output(id_, "value") for id_, _ in CAMPOS_MANUALES],
    Input("carga-manuales", "n_intervals"),
)
def cargar_valores_manuales(_n):
    """Al abrir el dashboard, completa los campos con lo guardado en Supabase."""
    if not ALMACEN_ACTIVO:
        raise dash.exceptions.PreventUpdate
    guardados = _almacen.leer()
    return [guardados.get(clave) for _, clave in CAMPOS_MANUALES]


@app.callback(
    Output("man-estado", "children"),
    [Input(id_, "value") for id_, _ in CAMPOS_MANUALES],
    prevent_initial_call=True,
)
def guardar_valores_manuales(*valores):
    """Persiste en Supabase cada cambio de los campos (vacío = borrar)."""
    if not ALMACEN_ACTIVO:
        raise dash.exceptions.PreventUpdate
    ok = _almacen.guardar({clave: v for (_, clave), v in zip(CAMPOS_MANUALES, valores)})
    return "Guardado en el servidor ✓" if ok else "No se pudo guardar en el servidor"


# ── Entry point ──────────────────────────────────────────────
if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8050))
    print(f"\n  Argo Dashboard — iniciando en http://localhost:{port}\n")
    app.run(debug=False, host="0.0.0.0", port=port)