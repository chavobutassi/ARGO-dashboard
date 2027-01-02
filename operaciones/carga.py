"""
Datos propios de operaciones, cargados desde un Excel (origen «real»).

El archivo se procesa en memoria: el servidor no lo guarda. El resultado tiene
la misma forma que el escenario de demostración, así el motor es uno solo.
Nunca se combina con el escenario sintético: se usa uno o el otro.
"""
import base64
import io
from datetime import date, datetime

from openpyxl import Workbook, load_workbook

from operaciones.datos import hoy_argentina

ORIGEN = "real"
MAX_BYTES = 2_000_000
MAX_FILAS = 20_000

# hoja: (obligatorias, opcionales)
HOJAS = {
    "frentes": (("id_frente", "nombre"), ("tipo",)),
    "stock": (("id_frente", "id_insumo", "insumo", "unidad", "cantidad_actual",
               "umbral_critico", "stock_minimo", "stock_objetivo"), ("consumo_plan_dia",)),
    "consumos": (("id_frente", "id_insumo", "fecha", "cantidad"), ("hectareas",)),
    "flota": (("id_equipo", "id_frente", "tipo", "estado"),
              ("id_insumo", "capacidad", "viajes_dia_max")),
    "rutas": (("id_ruta", "destino", "nombre", "distancia_km", "superficie", "tiempo_min",
               "riesgo_base", "es_principal", "estado"), ("viento_kmh", "lluvia_mm")),
}
HOJAS_OBLIGATORIAS = ("frentes", "stock", "consumos")
_NUMERICAS = {"cantidad_actual", "umbral_critico", "stock_minimo", "stock_objetivo",
              "consumo_plan_dia", "cantidad", "hectareas", "capacidad", "viajes_dia_max",
              "distancia_km", "tiempo_min", "riesgo_base", "viento_kmh", "lluvia_mm"}
_ESTADOS_FLOTA = ("Operativo", "Mantenimiento preventivo", "Mantenimiento correctivo",
                  "Fuera de servicio")
_ESTADOS_RUTA = ("Habilitada", "Restringida", "Cerrada")


def plantilla() -> bytes:
    """Excel vacío con las hojas, columnas e instrucciones."""
    wb = Workbook()
    ayuda = wb.active
    ayuda.title = "instrucciones"
    for linea in (
        "Completá las hojas frentes, stock y consumos (obligatorias). flota y rutas son opcionales.",
        "Una fila por dato. No cambies los nombres de las hojas ni de las columnas.",
        "fecha: día del consumo (dd/mm/aaaa). Cargá al menos 14 días para la predicción.",
        "stock: umbral_critico <= stock_minimo <= stock_objetivo.",
        "frentes: tus campos y depósitos.",
        "id_insumo: GASOIL, SEMILLA, FERT (fertilizante), AGRO (agroquímicos). Gasoil en litros.",
        "hectareas (opcional): hectáreas trabajadas ese día; la usa el simulador.",
        f"Estado de flota: {', '.join(_ESTADOS_FLOTA)}.",
        f"Estado de ruta: {', '.join(_ESTADOS_RUTA)}. es_principal: si / no. riesgo_base: 1 a 5.",
        "superficie: Asfalto, Ripio, Tierra o Mixta.",
    ):
        ayuda.append([linea])
    ayuda.column_dimensions["A"].width = 100
    for nombre, (obligatorias, opcionales) in HOJAS.items():
        hoja = wb.create_sheet(nombre)
        hoja.append([*obligatorias, *opcionales])
        for i in range(len(obligatorias) + len(opcionales)):
            hoja.column_dimensions[chr(65 + i)].width = 18
    salida = io.BytesIO()
    wb.save(salida)
    return salida.getvalue()


def _numero(v):
    if isinstance(v, str):
        v = v.strip().replace(",", ".")
    n = float(v)
    if n != n or n in (float("inf"), float("-inf")) or n < 0:
        raise ValueError
    return n


def _fecha(v):
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    texto = str(v).strip()
    for formato in ("%d/%m/%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(texto, formato).date()
        except ValueError:
            pass
    raise ValueError


def _leer(wb, errores):
    tablas = {}
    for nombre, (obligatorias, opcionales) in HOJAS.items():
        if nombre not in wb.sheetnames:
            if nombre in HOJAS_OBLIGATORIAS:
                errores.append(f"Falta la hoja «{nombre}».")
            tablas[nombre] = []
            continue
        filas = wb[nombre].iter_rows(values_only=True)
        titulos = [str(t).strip().lower() if t is not None else "" for t in next(filas, [])]
        faltan = [c for c in obligatorias if c not in titulos]
        if faltan:
            errores.append(f"Hoja «{nombre}»: faltan columnas {', '.join(faltan)}.")
            tablas[nombre] = []
            continue
        tabla = []
        for numero, fila in enumerate(filas, 2):
            if all(v is None or str(v).strip() == "" for v in fila):
                continue
            if len(tabla) >= MAX_FILAS:
                errores.append(f"Hoja «{nombre}»: más de {MAX_FILAS} filas.")
                break
            r = dict(zip(titulos, fila))
            limpio = {}
            for c in (*obligatorias, *opcionales):
                v = r.get(c)
                if v is None or str(v).strip() == "":
                    if c in obligatorias:
                        errores.append(f"{nombre}, fila {numero}: falta {c}.")
                    limpio[c] = None
                    continue
                try:
                    limpio[c] = (_numero(v) if c in _NUMERICAS else
                                 _fecha(v) if c == "fecha" else str(v).strip())
                except (ValueError, TypeError):
                    errores.append(f"{nombre}, fila {numero}: {c} no es válido ({str(v)[:20]}).")
                    limpio[c] = None
            limpio["_fila"] = numero
            tabla.append(limpio)
        tablas[nombre] = tabla
    return tablas


def _unicas(tabla, claves, nombre, errores):
    vistas = set()
    for r in tabla:
        k = tuple(r[c] for c in claves)
        if k in vistas:
            errores.append(f"{nombre}, fila {r['_fila']}: repetida ({' / '.join(map(str, k))}).")
        vistas.add(k)
    return vistas


def procesar(contenido: bytes, hoy: date | None = None):
    """(datos, []) si el archivo es válido; (None, [errores]) si no."""
    hoy = hoy or hoy_argentina()
    if len(contenido) > MAX_BYTES:
        return None, ["El archivo supera los 2 MB."]
    try:
        wb = load_workbook(io.BytesIO(contenido), read_only=True, data_only=True)
        errores = []
        t = _leer(wb, errores)
    except Exception:
        return None, ["No se pudo leer el archivo. Tiene que ser un Excel .xlsx."]
    if errores:
        return None, errores
    for nombre in HOJAS_OBLIGATORIAS:
        if not t[nombre]:
            errores.append(f"La hoja «{nombre}» está vacía.")

    frentes = {r["id_frente"]: r for r in t["frentes"]}
    _unicas(t["frentes"], ("id_frente",), "frentes", errores)
    stock = _unicas(t["stock"], ("id_frente", "id_insumo"), "stock", errores)
    _unicas(t["flota"], ("id_equipo",), "flota", errores)
    _unicas(t["rutas"], ("id_ruta",), "rutas", errores)
    _unicas(t["consumos"], ("id_frente", "id_insumo", "fecha", "cantidad", "hectareas"),
            "consumos", errores)
    unidades = {}
    for r in t["stock"]:
        if r["id_frente"] not in frentes:
            errores.append(f"stock, fila {r['_fila']}: el campo {r['id_frente']} no existe.")
        if not r["umbral_critico"] <= r["stock_minimo"] <= r["stock_objetivo"] \
                or r["stock_objetivo"] <= 0 or r["stock_minimo"] <= 0:
            errores.append(f"stock, fila {r['_fila']}: umbrales desordenados o en cero.")
        if unidades.setdefault(r["id_insumo"], r["unidad"]) != r["unidad"]:
            errores.append(f"stock, fila {r['_fila']}: {r['id_insumo']} usa dos unidades.")
    for r in t["consumos"]:
        if (r["id_frente"], r["id_insumo"]) not in stock:
            errores.append(f"consumos, fila {r['_fila']}: sin fila de stock para ese insumo.")
        if r["fecha"] > hoy:
            errores.append(f"consumos, fila {r['_fila']}: fecha futura.")
    for r in t["flota"]:
        if r["estado"] not in _ESTADOS_FLOTA:
            errores.append(f"flota, fila {r['_fila']}: estado desconocido.")
        if r["id_frente"] not in frentes:
            errores.append(f"flota, fila {r['_fila']}: el campo no existe.")
    for r in t["rutas"]:
        if r["estado"] not in _ESTADOS_RUTA:
            errores.append(f"rutas, fila {r['_fila']}: estado desconocido.")
        if r["destino"] not in frentes:
            errores.append(f"rutas, fila {r['_fila']}: el campo de destino no existe.")
        if not r["tiempo_min"] > 0 or not 1 <= r["riesgo_base"] <= 5:
            errores.append(f"rutas, fila {r['_fila']}: tiempo o riesgo fuera de rango.")
        if r["es_principal"].lower() not in ("si", "sí", "no"):
            errores.append(f"rutas, fila {r['_fila']}: es_principal debe ser si o no.")
    if errores:
        return None, errores
    return _armar(t, frentes, hoy), []


def _armar(t, frentes, hoy):
    autonomia = [{
        **{k: r[k] for k in ("id_frente", "id_insumo", "insumo", "unidad", "cantidad_actual",
                             "umbral_critico", "stock_minimo", "stock_objetivo",
                             "consumo_plan_dia")},
        "frente": frentes[r["id_frente"]]["nombre"],
        "tipo_frente": frentes[r["id_frente"]]["tipo"] or "—",
        "categoria": "—", "critico": True,
    } for r in t["stock"]]

    diario = {}
    for c in t["consumos"]:
        k = (c["id_frente"], c["id_insumo"], c["fecha"].isoformat())
        x = diario.setdefault(k, {"id_frente": k[0], "id_insumo": k[1], "fecha": k[2],
                                  "cantidad": 0, "hectareas": 0})
        x["cantidad"] += c["cantidad"]
        x["hectareas"] += c["hectareas"] or 0

    flota = [{k: e[k] for k in ("id_equipo", "id_frente", "tipo", "id_insumo", "capacidad",
                                "viajes_dia_max", "estado")} for e in t["flota"]]
    rutas = [{
        **{k: r[k] for k in ("id_ruta", "destino", "nombre", "distancia_km", "superficie",
                             "estado", "viento_kmh", "lluvia_mm")},
        "tiempo_min": int(r["tiempo_min"]), "riesgo_base": int(r["riesgo_base"]),
        "es_principal": r["es_principal"].lower() != "no",
        "origen": "BASE", "zona_clima": frentes[r["destino"]]["nombre"],
    } for r in t["rutas"]]

    alertas = []
    for s in autonomia:
        if s["cantidad_actual"] <= s["stock_minimo"]:
            critico = s["cantidad_actual"] <= s["umbral_critico"]
            alertas.append({"severidad": "Crítica" if critico else "Alta",
                            "descripcion": f"{s['insumo']} por debajo del "
                                           f"{'umbral crítico' if critico else 'mínimo'} en {s['frente']}"})
    alertas += [{"severidad": "Alta", "descripcion": f"{e['tipo']} {e['id_equipo']} fuera de servicio"}
                for e in flota if e["estado"] == "Fuera de servicio"]
    alertas += [{"severidad": "Alta", "descripcion": f"{r['nombre']}: ruta {r['estado'].lower()}"}
                for r in rutas if r["estado"] != "Habilitada"]
    alertas.sort(key=lambda a: a["severidad"] != "Crítica")

    return {"origen": ORIGEN, "hoy": hoy.isoformat(), "errores": [],
            "ultimo_consumo": max(c["fecha"] for c in t["consumos"]).isoformat(),
            "frentes": [
                {"id_frente": k, "nombre": v["nombre"]} for k, v in frentes.items()],
            "v_autonomia": autonomia, "v_consumo_diario": list(diario.values()),
            "flota": flota, "v_rutas_estado": rutas, "v_alertas_activas": alertas,
            "v_viajes_recientes": [], "v_viajes_kpi": []}


def desde_subida(contents: str, hoy: date | None = None):
    """Procesa lo que entrega dcc.Upload ('data:...;base64,XXXX')."""
    try:
        crudo = base64.b64decode(contents.split(",", 1)[1], validate=True)
    except (ValueError, IndexError, AttributeError):
        return None, ["No se pudo leer el archivo."]
    return procesar(crudo, hoy)
