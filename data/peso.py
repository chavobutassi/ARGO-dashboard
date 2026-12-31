"""
Control de peso total de camiones de carga (Anexo R del Decreto 779/95, texto
del Decreto 689/2026). Controla SOLO el peso total: los límites por eje, los
puentes y las rutas provinciales pueden ser más restrictivos.
"""
TOLERANCIA_T = 0.5   # apartado 5.1.5: tolerancia sobre el peso total

# clave: (nombre en pantalla, peso bruto máximo en toneladas)
CONFIGURACIONES = {
    "S1-D1":       ("Camión simple (S1-D1)", 16.5),
    "S1-D2":       ("Camión con dos ejes atrás (S1-D2)", 24.0),
    "S1-D2-D2":    ("Semi, dos ejes juntos atrás (S1-D2-D2)", 42.0),
    "S1-D2-D3":    ("Semi, tres ejes juntos atrás (S1-D2-D3)", 49.5),
    "S1-D2-D1-D2": ("Camión con acoplado (S1-D2-D1-D2)", 52.5),
    "BITREN-60":   ("Bitrén B0 / B1", 60.0),
    "BITREN-75":   ("Bitrén B2 / B3", 75.0),
}


def controlar(config, tara_t, carga_t):
    """Devuelve el veredicto de peso, o {"error": mensaje}."""
    if config not in CONFIGURACIONES or tara_t is None:
        return {"error": "Elegí el tipo de equipo y cargá la tara."}
    if tara_t <= 0 or (carga_t is not None and carga_t < 0):
        return {"error": "La tara debe ser mayor que cero y la carga no puede ser negativa."}
    maximo = CONFIGURACIONES[config][1]
    if tara_t >= maximo:
        return {"error": f"La tara ya alcanza el máximo del equipo ({maximo:g} t)."}
    r = {"maximo_t": maximo, "carga_maxima_t": round(maximo - tara_t, 2),
         "total_t": None, "estado": None, "exceso_t": None}
    if carga_t is None:
        return r
    total = round(tara_t + carga_t, 2)
    r["total_t"] = total
    if total <= maximo:
        r["estado"] = "DENTRO DEL LÍMITE"
    elif total <= maximo + TOLERANCIA_T:
        r["estado"] = "EN TOLERANCIA"
    else:
        r["estado"] = "EXCEDIDO"
        r["exceso_t"] = round(total - maximo, 2)
    return r
