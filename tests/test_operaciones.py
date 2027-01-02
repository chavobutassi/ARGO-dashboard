"""El motor en Python debe dar lo mismo que las vistas SQL originales de SOSTÉN."""
import copy
import json
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from operaciones import datos, motor

# Paridad del motor: escenario original de SOSTÉN (ARENA -> FERT, etapas -> hectareas)
AGRO = datos.ARCHIVO
datos.ARCHIVO = Path(__file__).parent / "datos" / "sosten_original.json"
snap = json.loads(datos.ARCHIVO.read_text(encoding="utf-8"))
base = date.fromisoformat(snap["generado_en"][:10])
d = datos.cargar(base)
assert d["errores"] == [], d["errores"]
t = motor.tablero(d)


def comparar(propio, original, claves, campos, tol=0.011):
    o = {tuple(r[k] for k in claves): r for r in original}
    p = {tuple(r[k] for k in claves): r for r in propio}
    assert set(o) == set(p), (set(o) ^ set(p))
    for k in o:
        for c in campos:
            a, b = p[k][c], o[k][c]
            if isinstance(b, (int, float)) and not isinstance(b, bool):
                assert a is not None and abs(a - b) <= tol, (k, c, a, b)
            else:
                assert a == b, (k, c, a, b)


comparar(t["autonomia"], snap["v_autonomia"], ("id_frente", "id_insumo"),
         ("consumo_real_dia", "dias_autonomia", "desvio_plan_pct", "pct_objetivo",
          "fecha_quiebre", "semaforo"))
comparar(t["balance"], snap["v_balance_reposicion"], ("id_frente", "id_insumo"),
         ("demanda_dia", "cap_operativa_dia", "cap_nominal_dia", "equipos_no_disp",
          "cobertura_pct", "balance_dia"), tol=0.051)
comparar(t["indice"], snap["v_indice_sostenimiento"], ("id_frente",),
         ("indice", "estado", "dias_autonomia_min", "insumo_limitante", "insumos_en_riesgo"),
         tol=0.0011)
comparar(t["rutas"], snap["v_rutas_estado"], ("id_ruta",), ("riesgo_efectivo", "condicion"))
assert sorted(a["accion"] for a in t["acciones"]) == \
    sorted(a["accion"] for a in snap["v_acciones_sugeridas"])
print("Motor = vistas SQL originales: OK")

# Correr el escenario a otra fecha no cambia los días de cobertura
otro = motor.autonomia(datos.cargar(date(2027, 3, 15)))
assert [r["dias_autonomia"] for r in otro] == [r["dias_autonomia"] for r in t["autonomia"]]
assert otro[0]["fecha_quiebre"] >= "2027-03-15"

# Simulador: el despacho urgente demora el quiebre; la ruta cerrada no entrega
copia = copy.deepcopy(d)
sin = {p["id_insumo"]: p for p in motor.proyectar(d, "FS-01", camiones=0)}
con = {p["id_insumo"]: p for p in motor.proyectar(d, "FS-01", camiones=0, gasoil_urgente=60)}
assert sin["FERT"]["capacidad_dia"] == 0 and sin["FERT"]["cero_h"] is not None
assert con["GASOIL"]["serie"][-1][1] >= sin["GASOIL"]["serie"][-1][1]
cerrada = {p["id_insumo"]: p for p in motor.proyectar(d, "FS-01", variante=False)}
assert cerrada["GASOIL"]["ruta_cerrada"] and cerrada["GASOIL"]["capacidad_dia"] == 0
assert d == copia, "el motor no debe modificar los datos"

# Monte Carlo reproducible, ordenado y sin resultado si faltan datos
fila = next(r for r in t["autonomia"] if r["id_frente"] == "FS-01" and r["id_insumo"] == "GASOIL")
m = motor.montecarlo_agotamiento(d, "FS-01", "GASOIL", fila["cantidad_actual"])
assert m == motor.montecarlo_agotamiento(d, "FS-01", "GASOIL", fila["cantidad_actual"])
assert m["p10"] <= m["p50"] <= m["p90"] and abs(m["p50"] - fila["dias_autonomia"]) < 0.3, (m, fila)
assert motor.montecarlo_agotamiento(d, "BASE-ANE", "FERT", 100) is None
s = motor.sensibilidad(fila)
assert s[-20] > s[0] > s[20] and abs(s[0] - fila["dias_autonomia"]) < 0.011
assert motor.tendencia(d, "FS-01", "FERT") is not None

# Validación: detecta duplicados, negativos y umbrales rotos
malo = copy.deepcopy(snap)
malo["v_consumo_diario"].append(dict(malo["v_consumo_diario"][0]))
malo["v_autonomia"][0]["cantidad_actual"] = -1
assert len(datos.validar(malo)) == 2
print("Simulación, predicción y validación: OK")

# ── Asistente ───────────────────────────────────────────────
from operaciones import asistente

for pregunta, tema in zip(asistente.EJEMPLOS, ("acciones", "quiebre", "flota", "rutas",
                                               "consumo", "agro", "informe")):
    r = asistente.responder(pregunta, d, None)
    assert r["tema"] == tema and r["lineas"] and r["confianza"], (pregunta, r)
assert "SINTÉTICO" in asistente.responder("informe", d)["datos"]
assert asistente.responder("receta de pizza", d)["tema"] is None
print("Asistente: OK")

# ── Interfaz integrada ──────────────────────────────────────
import os
import dashboard.app as dapp
from dashboard import acceso, ops


def clases(c):
    yield getattr(c, "className", None) or ""
    h = getattr(c, "children", None)
    for x in h if isinstance(h, (list, tuple)) else [h]:
        if hasattr(x, "to_plotly_json"):
            yield from clases(x)


todas = " ".join(clases(dapp.app.layout)).split()
assert all(f"mod-{m}" in todas for m, _ in ops.MODULOS), [m for m, _ in ops.MODULOS if f"mod-{m}" not in todas]
cliente = dapp.server.test_client()
assert cliente.get("/_dash-layout").status_code == 200

# Cada callback de los módulos responde para todos los frentes
fn = {k: v["callback"].__wrapped__ for k, v in dapp.app.callback_map.items()}
def llamar(salida, *args):
    return next(f for k, f in fn.items() if salida in k)(*args)
def recorrer(mios, frentes_):
    for f in frentes_:
        for salida in ("ops-autonomia", "ops-flota", "ops-prediccion"):
            llamar(salida, f, mios)
        ha, camiones = llamar("sim-hectareas", f, mios)
        llamar("sim-resultado", f, ha, camiones, "auto", 60, mios)
    for salida in ("ops-resumen", "ops-ambiente", "ops-decision", "ops-calidad"):
        llamar(salida, None, mios)
    llamar("sim-origen", mios)
    llamar("ops-frente", mios, None)
    llamar("asis-respuesta", 1, "Informe", None, mios)


# El panel usa el escenario agro
datos.ARCHIVO = AGRO
agro = datos.cargar()
assert agro["errores"] == [], agro["errores"]
recorrer(None, [i["id_frente"] for i in motor.tablero(agro)["indice"]])
assert motor.hectareas_promedio(agro, "C1") > 0
assert {p["id_insumo"] for p in motor.proyectar(agro, "C1")} == {"GASOIL", "SEMILLA", "FERT", "AGRO"}

# Acceso opcional con clave
from flask import Flask
import base64
app_f = Flask("x")
app_f.route("/")(lambda: "ok")
assert acceso.proteger(app_f) is False
os.environ["ARGO_PASSWORD"] = "prueba"
app_g = Flask("y")
app_g.route("/")(lambda: "ok")
assert acceso.proteger(app_g) is True
del os.environ["ARGO_PASSWORD"]
ok = {"Authorization": "Basic " + base64.b64encode(b"argo:prueba").decode()}
mal = {"Authorization": "Basic " + base64.b64encode(b"argo:otra").decode()}
assert app_g.test_client().get("/").status_code == 401
assert app_g.test_client().get("/", headers=mal).status_code == 401
assert app_g.test_client().get("/", headers=ok).status_code == 200
print("Interfaz integrada y acceso: OK")

# ── Datos propios desde Excel ───────────────────────────────
import io
from datetime import timedelta
from openpyxl import load_workbook
from operaciones import carga

HOY = datos.hoy_argentina()


def libro(**hojas):
    wb = load_workbook(io.BytesIO(carga.plantilla()))
    for nombre, filas in hojas.items():
        titulos = [c.value for c in wb[nombre][1]]
        for f in filas:
            wb[nombre].append([f.get(c) for c in titulos])
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


base_ok = dict(
    frentes=[{"id_frente": "A", "nombre": "Campo A"}],
    stock=[{"id_frente": "A", "id_insumo": "GASOIL", "insumo": "Gasoil", "unidad": "m3",
            "cantidad_actual": 50, "umbral_critico": 20, "stock_minimo": 40,
            "stock_objetivo": 200}],
    consumos=[{"id_frente": "A", "id_insumo": "GASOIL",
               "fecha": (HOY - timedelta(days=i)).strftime("%d/%m/%Y"), "cantidad": "10,0"}
              for i in range(1, 15)])
propio, errores = carga.procesar(libro(**base_ok))
assert errores == [], errores
fila = motor.autonomia(propio)[0]
assert fila["dias_autonomia"] == 5 and fila["consumo_real_dia"] == 10, fila
assert motor.montecarlo_agotamiento(propio, "A", "GASOIL", 50)["p50"] == 5
assert "reales" in asistente.responder("informe", propio)["datos"]
recorrer(propio, ["A"])
# Consumos viejos: no se inventa autonomía
viejo, _ = carga.procesar(libro(**base_ok), HOY + timedelta(days=60))
assert motor.autonomia(viejo)[0]["dias_autonomia"] is None
recorrer(viejo, ["A"])
# Errores claros y nada se carga a medias
for cambio, texto in (
        ({"consumos": []}, "vacía"),
        ({"consumos": base_ok["consumos"] + base_ok["consumos"][:1]}, "repetida"),
        ({"stock": [{**base_ok["stock"][0], "cantidad_actual": -1}]}, "no es válido"),
        ({"stock": [{**base_ok["stock"][0], "stock_minimo": 500}]}, "umbrales"),
        ({"consumos": [{**base_ok["consumos"][0], "fecha": "01/01/2099"}]}, "futura")):
    r, errores = carga.procesar(libro(**{**base_ok, **cambio}))
    assert r is None and any(texto in e for e in errores), (texto, errores)
assert carga.procesar(b"no es excel")[0] is None
assert carga.procesar(b"x" * (carga.MAX_BYTES + 1))[0] is None
assert carga.desde_subida("basura")[0] is None
print("Datos propios: OK")

# ── Preguntas en inglés ─────────────────────────────────────
for pregunta, tema in (("What should I do now?", "acciones"), ("What runs out first?", "quiebre"),
                       ("Is the fleet enough?", "flota"), ("How are the roads?", "rutas"),
                       ("Compare consumption with last week", "consumo"),
                       ("What is the farm risk?", "agro"), ("Situation report", "informe")):
    assert asistente.tema_de(pregunta) == tema, (pregunta, asistente.tema_de(pregunta))
print("Preguntas en inglés: OK")

# ── Una carga vieja no pasa por actual ──────────────────────
from dashboard import ops as _ops
guardado = {**viejo, "hoy": "2000-01-01"}
assert _ops._datos(guardado)["hoy"] == datos.hoy_argentina().isoformat()
print("Fecha vigente: OK")

# ── Sin flota ni rutas no se afirma nada sobre ellas ────────
assert "No cargaste datos de flota" in asistente.responder("flota", propio)["lineas"][0]
assert asistente.responder("rutas", propio)["lineas"] == ["No cargaste datos de rutas."]
assert "Sin datos de rutas." in asistente.responder("informe", propio)["lineas"]

# ── Freno a los intentos de clave ───────────────────────────
os.environ["ARGO_PASSWORD"] = "clave"
app_g = Flask("y")
app_g.route("/")(lambda: "ok")
assert acceso.proteger(app_g)
cg = app_g.test_client()
cab = lambda c: {"Authorization": "Basic " + base64.b64encode(f"argo:{c}".encode()).decode()}
for _ in range(15):
    assert cg.get("/").status_code == 401  # sin clave no cuenta
for _ in range(10):
    assert cg.get("/", headers=cab("mala")).status_code == 401
assert cg.get("/", headers=cab("clave")).status_code == 429
assert cg.get("/", headers={**cab("clave"), "True-Client-IP": "9.9.9.9"}).status_code == 200
del os.environ["ARGO_PASSWORD"]
print("Revisión: OK")
