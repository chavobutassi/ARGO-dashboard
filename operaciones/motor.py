"""
Motor analítico de sostenimiento. Traslada a Python las vistas SQL y el
simulador de SOSTÉN (db/02_logica.sql y dashboard/sosten.html) sin cambiar sus
reglas; tests/test_operaciones.py compara los resultados con los originales.

No modifica los datos de entrada: todas las funciones son de solo lectura.
"""
import random
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from math import floor
from statistics import mean

# Fracción del consumo que escala con las hectáreas trabajadas por día
ESCALA_HECTAREAS = {"SEMILLA": 1, "FERT": 1, "AGRO": 1, "GASOIL": 0.6}
_BASE_STOCK = ("id_frente", "frente", "tipo_frente", "id_insumo", "insumo", "categoria",
               "unidad", "critico", "cantidad_actual", "umbral_critico",
               "stock_minimo", "stock_objetivo", "consumo_plan_dia")
MIN_DIAS_MONTECARLO = 7


def _r(x, n=2):
    """Redondeo como ROUND de PostgreSQL (la mitad se aleja del cero)."""
    return float(Decimal(str(x)).quantize(Decimal(1).scaleb(-n), rounding=ROUND_HALF_UP))


def _semaforo(r, dias):
    if r["cantidad_actual"] <= r["umbral_critico"] or (dias is not None and dias < 1):
        return "Crítico"
    if r["cantidad_actual"] <= r["stock_minimo"] or (dias is not None and dias < 2):
        return "Bajo"
    if r["cantidad_actual"] <= r["stock_objetivo"] * 0.5 or (dias is not None and dias < 3):
        return "Atención"
    return "Normal"


def autonomia(d: dict) -> list[dict]:
    """Días de cobertura por frente e insumo (vista v_autonomia)."""
    hoy = date.fromisoformat(d["hoy"])
    desde, hasta = (hoy - timedelta(days=7)).isoformat(), (hoy - timedelta(days=1)).isoformat()
    ventana = [c for c in d["v_consumo_diario"] if desde <= c["fecha"] <= hasta]
    total, dias_frente = {}, {}
    for c in ventana:
        k = (c["id_frente"], c["id_insumo"])
        total[k] = total.get(k, 0) + c["cantidad"]
        dias_frente.setdefault(c["id_frente"], set()).add(c["fecha"])

    filas = []
    for s in d["v_autonomia"]:
        r = {k: s[k] for k in _BASE_STOCK}
        k = (r["id_frente"], r["id_insumo"])
        real = _r(total[k] / len(dias_frente[r["id_frente"]])) if k in total else None
        plan = r["consumo_plan_dia"]
        dias = r["cantidad_actual"] / real if real else None
        r.update(
            consumo_real_dia=real,
            dias_autonomia=None if dias is None else _r(dias),
            desvio_plan_pct=_r(100 * (real - plan) / plan, 1) if real and plan else None,
            pct_objetivo=_r(100 * r["cantidad_actual"] / r["stock_objetivo"], 1),
            fecha_quiebre=None if dias is None else (hoy + timedelta(days=floor(dias))).isoformat(),
            semaforo=_semaforo(r, dias),
        )
        filas.append(r)
    return sorted(filas, key=lambda r: (r["dias_autonomia"] is None, r["dias_autonomia"] or 0))


def balance_reposicion(d: dict, aut: list[dict]) -> list[dict]:
    """¿La flota operativa repone lo que se consume? (v_balance_reposicion)"""
    cap, nominal, fuera = {}, {}, {}
    for e in d["flota"]:
        if not e["id_insumo"]:
            continue
        k = (e["id_frente"], e["id_insumo"])
        v = (e["capacidad"] or 0) * (e["viajes_dia_max"] or 0)
        nominal[k] = nominal.get(k, 0) + v
        operativo = e["estado"] == "Operativo"
        cap[k] = cap.get(k, 0) + (v if operativo else 0)
        fuera[k] = fuera.get(k, 0) + (0 if operativo else 1)
    filas = []
    for r in aut:
        k = (r["id_frente"], r["id_insumo"])
        if k not in nominal:
            continue
        demanda = r["consumo_real_dia"] or r["consumo_plan_dia"]
        filas.append({
            "id_frente": k[0], "frente": r["frente"], "id_insumo": k[1], "insumo": r["insumo"],
            "unidad": r["unidad"], "demanda_dia": demanda, "cap_operativa_dia": cap[k],
            "cap_nominal_dia": nominal[k], "equipos_no_disp": fuera[k],
            "cobertura_pct": _r(100 * cap[k] / demanda, 1) if demanda else None,
            "balance_dia": _r(cap[k] - demanda) if demanda else None,
        })
    return sorted(filas, key=lambda f: (f["cobertura_pct"] is None, f["cobertura_pct"] or 0))


def indice_sostenimiento(aut: list[dict]) -> list[dict]:
    """Índice 0 a 1 por frente e insumo limitante (v_indice_sostenimiento)."""
    frentes = {}
    for r in aut:
        frentes.setdefault(r["id_frente"], []).append(r)
    filas = []
    for id_frente, items in frentes.items():
        indice = mean(min(r["cantidad_actual"] / r["stock_objetivo"], 1) for r in items)
        con_dias = sorted((r for r in items if r["dias_autonomia"] is not None),
                          key=lambda r: r["dias_autonomia"])
        estado = ("Óptimo" if indice >= 0.80 else "Aceptable" if indice >= 0.50
                  else "Comprometido" if indice >= 0.30 else "Crítico")
        filas.append({
            "id_frente": id_frente, "frente": items[0]["frente"],
            "indice": _r(indice, 3), "estado": estado,
            "dias_autonomia_min": con_dias[0]["dias_autonomia"] if con_dias else None,
            "insumo_limitante": con_dias[0]["insumo"] if con_dias else None,
            "insumos_en_riesgo": sum(r["semaforo"] in ("Crítico", "Bajo") for r in items),
        })
    return sorted(filas, key=lambda f: (f["dias_autonomia_min"] is None,
                                        f["dias_autonomia_min"] or 0))


def rutas(d: dict) -> list[dict]:
    """Riesgo efectivo: base + viento + lluvia sobre ripio o tierra (v_rutas_estado)."""
    filas = []
    for s in d["v_rutas_estado"]:
        r = dict(s)
        viento, lluvia = r.get("viento_kmh") or 0, r.get("lluvia_mm") or 0
        extra_viento = 2 if viento >= 70 else 1 if viento >= 50 else 0
        if r["superficie"] in ("Tierra", "Ripio") and lluvia >= 10:
            extra_lluvia = 2
        else:
            extra_lluvia = 1 if lluvia >= 3 else 0
        riesgo = min(5, r["riesgo_base"] + extra_viento + extra_lluvia)
        r["riesgo_efectivo"] = riesgo
        r["condicion"] = ("Cerrada" if r["estado"] == "Cerrada" else
                          "Recomendar cierre" if riesgo >= 5 else
                          "Circular con restricción" if riesgo >= 4 else "Normal")
        filas.append(r)
    return filas


def acciones(aut, balance, rts, indice) -> list[dict]:
    """Reglas que convierten indicadores en acciones (v_acciones_sugeridas)."""
    nombres = {f["id_frente"]: f["frente"] for f in indice}
    minimos = {f["id_frente"]: f["dias_autonomia_min"] for f in indice}
    lista = []

    def _agregar(prioridad, urgencia, id_frente, texto, sustento):
        lista.append({"prioridad": prioridad, "urgencia": urgencia, "id_frente": id_frente,
                      "frente": nombres.get(id_frente, id_frente), "accion": texto,
                      "sustento": sustento})

    for a in aut:
        if a["dias_autonomia"] is not None and a["dias_autonomia"] < 2:
            q = date.fromisoformat(a["fecha_quiebre"])
            _agregar(1, a["dias_autonomia"], a["id_frente"],
                     f"Priorizar despacho de {a['insumo'].lower()} a {a['frente']}: cubre "
                     f"{a['dias_autonomia']:.1f} días (quiebre estimado {q:%d/%m}).",
                     "Stock actual y consumo de los últimos 7 días")
    for p in rts:
        if not p["es_principal"] or p["condicion"] not in ("Cerrada", "Recomendar cierre"):
            continue
        for alt in rts:
            if (alt["origen"], alt["destino"]) == (p["origen"], p["destino"]) \
                    and not alt["es_principal"] and alt["estado"] == "Habilitada":
                base = minimos.get(p["destino"])
                _agregar(1, None if base is None else base + 0.01, p["destino"],
                         f"Desviar el tráfico de {p['nombre']} por {alt['nombre']} "
                         f"(+{alt['distancia_km'] - p['distancia_km']:.0f} km, "
                         f"+{alt['tiempo_min'] - p['tiempo_min']} min por viaje).",
                         "Estado de la ruta, viento y lluvia del día")
    for b in balance:
        if b["cobertura_pct"] is not None and b["cobertura_pct"] < 100:
            _agregar(2, 10 + b["cobertura_pct"] / 100, b["id_frente"],
                     f"Reforzar flota de {b['insumo'].lower()} para {b['frente']}: la capacidad "
                     f"operativa cubre el {b['cobertura_pct']:.0f}% del consumo "
                     f"({abs(b['balance_dia']):.0f} {b['unidad']}/día de déficit).",
                     "Capacidad de la flota operativa y consumo diario")
    for a in aut:
        if a["desvio_plan_pct"] is not None and a["desvio_plan_pct"] > 15:
            _agregar(3, 20, a["id_frente"],
                     f"Revisar consumo de {a['insumo'].lower()} en {a['frente']}: "
                     f"{a['desvio_plan_pct']:.0f}% sobre el plan.",
                     "Consumo real frente al plan")
    return sorted(lista, key=lambda x: (x["urgencia"] is None, x["urgencia"] or 0))


# ── Simulación y predicción ─────────────────────────────────
def hectareas_promedio(d: dict, id_frente: str):
    """Hectáreas por día de los últimos 7 días con trabajo registrado."""
    por_dia = {}
    for c in d["v_consumo_diario"]:
        if c["id_frente"] == id_frente and (c.get("hectareas") or 0) > 0:
            por_dia[c["fecha"]] = max(por_dia.get(c["fecha"], 0), c["hectareas"])
    dias = sorted(por_dia, reverse=True)[:7]
    return mean(por_dia[f] for f in dias) if dias else None


def proyectar(d, id_frente, hectareas=None, camiones=None, variante=None,
              gasoil_urgente=0, horas=120, paso=2) -> list[dict]:
    """
    Proyecta el stock de un frente con la flota trabajando (simulador original).
    `variante` None usa la ruta alternativa solo si la principal está cerrada.
    """
    aut = autonomia(d)
    propias = [r for r in rutas(d) if r["destino"] == id_frente]
    principal = next((r for r in propias if r["es_principal"]), None)
    alterna = next((r for r in propias if not r["es_principal"]), None)
    if variante is None:
        variante = bool(principal and principal["estado"] == "Cerrada" and alterna)
    ruta = alterna if variante and alterna else principal
    cerrada = bool(ruta and ruta["estado"] == "Cerrada")
    factor = 1 if not ruta or not principal else (
        0 if cerrada else principal["tiempo_min"] / ruta["tiempo_min"])
    ha_ref = hectareas_promedio(d, id_frente)
    ha_ref = None if ha_ref is None else round(ha_ref)
    llegada = ruta["tiempo_min"] / 60 if ruta else 3

    salida = []
    for r in aut:
        if r["id_frente"] != id_frente or not (r["consumo_real_dia"] or r["consumo_plan_dia"]):
            continue
        equipos = [e for e in d["flota"] if e["id_frente"] == id_frente
                   and e["id_insumo"] == r["id_insumo"]]
        cap = sum((e["capacidad"] or 0) * (e["viajes_dia_max"] or 0)
                  for e in equipos if e["estado"] == "Operativo")
        if r["id_insumo"] == "FERT" and equipos and camiones is not None:
            cap = camiones * (equipos[0]["capacidad"] * equipos[0]["viajes_dia_max"])
        cap *= factor
        demanda = r["consumo_real_dia"] or r["consumo_plan_dia"]
        if hectareas is not None and ha_ref:
            k = ESCALA_HECTAREAS.get(r["id_insumo"], 0)
            demanda *= 1 - k + k * hectareas / ha_ref

        stock, cero, minimo, serie = r["cantidad_actual"], None, None, []
        for h in range(0, horas + 1, paso):
            if h > 0:
                stock += (cap - demanda) * paso / 24
            if (r["id_insumo"] == "GASOIL" and gasoil_urgente > 0
                    and h - paso < llegada <= h and not cerrada):
                stock += gasoil_urgente
            stock = max(0, stock)
            if minimo is None and stock <= r["stock_minimo"] and h > 0:
                minimo = h
            if cero is None and stock <= 0.0001:
                cero = h
            serie.append((h, stock))
        salida.append({"id_insumo": r["id_insumo"], "insumo": r["insumo"], "unidad": r["unidad"],
                       "capacidad_dia": cap, "demanda_dia": demanda, "cero_h": cero,
                       "minimo_h": minimo, "stock_minimo": r["stock_minimo"], "serie": serie,
                       "ruta_cerrada": cerrada})
    return salida


def _consumos_de(d, id_frente, id_insumo):
    hoy = d["hoy"]
    return [c["cantidad"] for c in sorted(d["v_consumo_diario"], key=lambda c: c["fecha"])
            if c["id_frente"] == id_frente and c["id_insumo"] == id_insumo and c["fecha"] < hoy]


def montecarlo_agotamiento(d, id_frente, id_insumo, stock, factor=1.0, n=2000, semilla=7):
    """
    Días hasta agotar `stock` SIN reposición, remuestreando los consumos diarios
    observados (bootstrap). Supone que los días próximos se parecen a los de las
    últimas dos semanas. None si hay menos de 7 días observados.
    """
    historia = _consumos_de(d, id_frente, id_insumo)
    if len(historia) < MIN_DIAS_MONTECARLO or factor <= 0 or mean(historia) <= 0:
        return None
    azar = random.Random(semilla)
    resultados = []
    for _ in range(n):
        resto, dias = stock, 0.0
        while dias < 365:
            consumo = azar.choice(historia) * factor
            if consumo >= resto:
                dias += resto / consumo if consumo else 1
                break
            resto -= consumo
            dias += 1
        resultados.append(dias)
    resultados.sort()
    return {"p10": round(resultados[n // 10], 2), "p50": round(resultados[n // 2], 2),
            "p90": round(resultados[n * 9 // 10], 2), "dias_observados": len(historia),
            "iteraciones": n}


def tendencia(d, id_frente, id_insumo):
    """Consumo medio de los últimos 7 días contra los 7 anteriores (% de cambio)."""
    h = _consumos_de(d, id_frente, id_insumo)
    if len(h) < 14:
        return None
    anterior, ultima = mean(h[-14:-7]), mean(h[-7:])
    return {"anterior": round(anterior, 2), "ultima": round(ultima, 2),
            "cambio_pct": round(100 * (ultima - anterior) / anterior, 1) if anterior else None}


def sensibilidad(fila_autonomia, variaciones=(-20, -10, 0, 10, 20)):
    """Días de cobertura si el consumo cambia en cada porcentaje."""
    real, stock = fila_autonomia["consumo_real_dia"], fila_autonomia["cantidad_actual"]
    if not real:
        return None
    return {v: round(stock / (real * (1 + v / 100)), 2) for v in variaciones}


def tablero(d: dict) -> dict:
    """Todo lo que muestran los módulos, calculado una sola vez."""
    aut = autonomia(d)
    bal, rts, ind = balance_reposicion(d, aut), rutas(d), indice_sostenimiento(aut)
    return {"autonomia": aut, "balance": bal, "rutas": rts, "indice": ind,
            "acciones": acciones(aut, bal, rts, ind), "alertas": d["v_alertas_activas"],
            "viajes": d["v_viajes_recientes"], "flota": d["flota"]}
