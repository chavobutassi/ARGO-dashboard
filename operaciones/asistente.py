"""
Asistente de consultas: responde preguntas con reglas sobre los datos que ya
calculó la plataforma. NO usa un modelo de inteligencia artificial, no inventa
respuestas y no modifica datos. Cada respuesta indica sustento, fecha y
confianza.
"""
import unicodedata

from operaciones import motor

TEMAS = [
    ("acciones", ("que hago", "accion", "recomend", "priorid", "decid", "urgente", "should i do", "action", "what now")),
    ("quiebre", ("quiebre", "queda sin", "agota", "stock", "autonomia", "cobertura", "dias", "run out", "runs out", "days of", "stock-out")),
    ("flota", ("flota", "camion", "cisterna", "equipo", "reposicion", "fleet", "truck")),
    ("rutas", ("ruta", "camino", "viento", "lluvia", "clima", "road", "route", "wind", "rain", "weather")),
    ("consumo", ("consumo", "desvi", "anomal", "tendencia", "compar", "periodo", "consumption", "trend")),
    ("agro", ("riesgo", "agro", "campo", "score", "cultivo", "venta", "risk", "farm", "crop", "sale")),
    ("alertas", ("alerta", "alert")),
    ("informe", ("informe", "resum", "situacion", "estado", "reporte", "report", "summary", "situation", "status")),
]
EJEMPLOS = ["¿Qué hago ahora?", "¿Qué se queda sin stock primero?", "¿Alcanza la flota?",
            "¿Cómo están las rutas?", "Comparar consumo con la semana anterior",
            "¿Cuál es el riesgo agro?", "Informe de situación"]


def _limpiar(texto: str) -> str:
    base = unicodedata.normalize("NFKD", texto.lower())
    return "".join(c for c in base if not unicodedata.combining(c))


def tema_de(pregunta: str):
    limpio = _limpiar(pregunta or "")
    return next((tema for tema, claves in TEMAS if any(c in limpio for c in claves)), None)


def _sustento(d):
    if d.get("origen") == "real":
        return {"datos": "Tu archivo de operaciones (datos reales cargados)",
                "fecha": f"{d['hoy']} · último consumo cargado {d['ultimo_consumo']}",
                "confianza": "Según lo que cargaste; ARGO valida el formato, no la veracidad"}
    return {"datos": "Escenario de sostenimiento SOSTÉN (SINTÉTICO, ficticio)",
            "fecha": d["hoy"],
            "confianza": "Cálculo exacto sobre datos ficticios: no sirve para operar"}


def _agro(sitrep):
    if not sitrep:
        return {"lineas": ["Todavía no hay un análisis agro. Tocá «Actualizar»."],
                "datos": "Sin datos", "fecha": "—", "confianza": "Sin confianza"}
    evaluados = [r for r in sitrep["riesgos"] if r.get("score") is not None]
    lineas = [f"{r['nombre']}: {r['nivel']} ({r['score']:.2f})"
              for r in sorted(evaluados, key=lambda r: -r["score"])[:3]]
    total = len(sitrep["riesgos"])
    return {"lineas": lineas or ["Ningún riesgo tiene datos suficientes."],
            "datos": "Análisis agro de ARGO (fuentes reales y cargas manuales)",
            "fecha": str(sitrep.get("timestamp", "último análisis"))[:16].replace("T", " "),
            "confianza": f"{len(evaluados)} de {total} riesgos con datos"}


def responder(pregunta: str, d: dict, sitrep=None) -> dict:
    """{tema, lineas, datos, fecha, confianza}"""
    tema = tema_de(pregunta)
    if tema is None:
        return {"tema": None, "datos": "—", "fecha": "—", "confianza": "—",
                "lineas": ["No sé responder eso. Probá con: " + " · ".join(EJEMPLOS)]}
    if tema == "agro":
        return {"tema": tema, **_agro(sitrep)}

    t = motor.tablero(d)
    if tema == "acciones":
        lineas = [a["accion"] for a in t["acciones"][:5]] or ["No hay acciones pendientes."]
    elif tema == "quiebre":
        lineas = [f"{r['frente']}: {r['insumo']} cubre {r['dias_autonomia']:.1f} días "
                  f"({r['semaforo']})" for r in t["autonomia"]
                  if r["dias_autonomia"] is not None][:5]
    elif tema == "flota" and not t["flota"]:
        lineas = ["No cargaste datos de flota: no se puede saber si alcanza."]
    elif tema == "flota":
        cortas = [b for b in t["balance"] if b["cobertura_pct"] is not None
                  and b["cobertura_pct"] < 100]
        lineas = [f"{b['frente']}: la flota repone el {b['cobertura_pct']:.0f}% de "
                  f"{b['insumo'].lower()}" for b in cortas] or ["La flota alcanza a reponer."]
        fuera = sum(e["estado"] != "Operativo" for e in t["flota"])
        lineas.append(f"{fuera} equipos no están operativos.")
    elif tema == "rutas" and not t["rutas"]:
        lineas = ["No cargaste datos de rutas."]
    elif tema == "rutas":
        lineas = [f"{r['nombre']}: {r['condicion']} (riesgo {r['riesgo_efectivo']} de 5)"
                  for r in t["rutas"]]
    elif tema == "consumo":
        cambios = []
        for r in t["autonomia"]:
            x = motor.tendencia(d, r["id_frente"], r["id_insumo"])
            if x and x["cambio_pct"] is not None:
                cambios.append((x["cambio_pct"], r))
        cambios.sort(key=lambda c: -abs(c[0]))
        lineas = [f"{r['frente']}, {r['insumo'].lower()}: {p:+.1f}% contra la semana anterior"
                  + (f"; {r['desvio_plan_pct']:+.1f}% contra el plan"
                     if r["desvio_plan_pct"] is not None else "") for p, r in cambios[:5]]
    elif tema == "alertas":
        lineas = [f"{a['severidad']}: {a['descripcion']}" for a in t["alertas"][:6]]
        lineas = lineas or ["No hay alertas activas."]
    else:
        peor = next((r for r in t["autonomia"] if r["dias_autonomia"] is not None), None)
        cerradas = [r["nombre"] for r in t["rutas"] if r["estado"] == "Cerrada"]
        lineas = [f"Primer quiebre: {peor['insumo']} en {peor['frente']} "
                  f"({peor['dias_autonomia']:.1f} días)." if peor else "Sin quiebres previstos.",
                  f"{len(t['alertas'])} alertas activas y {len(t['acciones'])} acciones sugeridas.",
                  "Rutas cerradas: " + (", ".join(cerradas) or "ninguna") + "." if t["rutas"]
                  else "Sin datos de rutas."]
        lineas += [a["accion"] for a in t["acciones"][:3]]
    return {"tema": tema, "lineas": lineas or ["No hay datos para responder eso."],
            **_sustento(d)}
