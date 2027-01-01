"""
Datos del módulo de sostenimiento (proveniente de SOSTÉN).

ESCENARIO SINTÉTICO: la operadora, los bloques, la flota y el stock son
ficticios. Es una copia del snapshot de chavobutassi/sosten y sus fechas se
corren al día de hoy. Nunca debe mezclarse con datos reales ni presentarse
como tal: por eso toda la salida lleva la etiqueta ORIGEN.
"""
import copy
import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ORIGEN = "sintético"
FUENTE = "Escenario de demostración SOSTÉN (ficticio)"
ARCHIVO = Path(__file__).with_name("escenario.json")

_TABLAS = ("frentes", "flota", "v_consumo_diario", "v_rutas_estado",
           "v_alertas_activas", "v_viajes_recientes", "v_viajes_kpi", "v_autonomia")


def hoy_argentina() -> date:
    return datetime.now(timezone(timedelta(hours=-3))).date()


def validar(snap: dict) -> list[str]:
    """Errores de integridad del escenario. Lista vacía si está sano."""
    errores = [f"Falta la tabla {t}" for t in _TABLAS if t not in snap]
    if errores:
        return errores
    frentes = {f["id_frente"] for f in snap["frentes"]}
    vistos = set()
    for c in snap["v_consumo_diario"]:
        clave = (c["id_frente"], c["id_insumo"], c["fecha"])
        if clave in vistos:
            errores.append(f"Consumo duplicado: {clave}")
        vistos.add(clave)
        if c["id_frente"] not in frentes:
            errores.append(f"Consumo de un frente inexistente: {c['id_frente']}")
        if c["cantidad"] < 0:
            errores.append(f"Consumo negativo: {clave}")
    unidades = {}
    for s in snap["v_autonomia"]:
        if s["cantidad_actual"] < 0:
            errores.append(f"Stock negativo: {s['id_frente']} {s['id_insumo']}")
        if not s["umbral_critico"] <= s["stock_minimo"] <= s["stock_objetivo"]:
            errores.append(f"Umbrales desordenados: {s['id_frente']} {s['id_insumo']}")
        if unidades.setdefault(s["id_insumo"], s["unidad"]) != s["unidad"]:
            errores.append(f"Unidades distintas para {s['id_insumo']}")
    return errores


def cargar(hoy: date | None = None) -> dict:
    """Escenario con las fechas de consumo llevadas a `hoy`."""
    snap = json.loads(ARCHIVO.read_text(encoding="utf-8"))
    hoy = hoy or hoy_argentina()
    base = date.fromisoformat(snap["generado_en"][:10])
    salto = hoy - base
    d = copy.deepcopy(snap)
    for c in d["v_consumo_diario"]:
        c["fecha"] = (date.fromisoformat(c["fecha"]) + salto).isoformat()
    d["origen"] = ORIGEN
    d["hoy"] = hoy.isoformat()
    d["escenario_generado"] = base.isoformat()
    d["errores"] = validar(snap)
    return d
