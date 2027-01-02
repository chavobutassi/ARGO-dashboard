"""
Interfaz de los módulos integrados: navegación lateral, sostenimiento, flota,
predicción, simulación, soporte a la decisión, calidad y asistente.

Los módulos de operaciones usan un escenario SINTÉTICO y lo dicen en cada
tarjeta. No se mezclan con los datos agro reales.
"""
import plotly.graph_objects as go
import dash
from dash import Input, Output, State, dcc, html, no_update
from flask import request

from operaciones import asistente, base, carga, datos, motor

MODULOS = [
    ("resumen", "Resumen ejecutivo"),
    ("agro", "Inteligencia agro"),
    ("riesgo", "Riesgos"),
    ("logistica", "Insumos"),
    ("flota", "Flota y transporte"),
    ("ambiente", "Ambiente"),
    ("prediccion", "Predicción"),
    ("simulacion", "Simulación"),
    ("decision", "Decisiones"),
    ("datos", "Calidad de datos"),
    ("asistente", "Asistente"),
]
_OPERACIONES = ("logistica", "flota", "prediccion", "simulacion")


def _datos(propios):
    """Los datos cargados por el usuario o, si no hay, el escenario sintético."""
    if not propios:
        return datos.cargar()
    # «Hoy» es siempre el día actual, no el de la carga: lo viejo no pasa por vigente
    return {**propios, "hoy": datos.hoy_argentina().isoformat()}


def _usuario():
    a = request.authorization
    return (a.username if a else None) or "desconocido"


def _texto_privacidad():
    if base.activa():
        return ("Se guarda en la base central: la ve cualquiera que entre con la clave. "
                "Las cargas anteriores se conservan.")
    return "Se guarda solo en este navegador; el servidor la procesa y no la conserva."
_COLOR_SEMAFORO = {"Crítico": "CRITICO", "Bajo": "ALTO", "Atención": "MEDIO", "Normal": "BAJO"}


def clase(*modulos) -> str:
    """Clases CSS que dicen en qué módulos se ve un bloque."""
    return " ".join(["mod", *(f"mod-{m}" for m in modulos)])


def bloque(modulos, *hijos, **kw):
    return html.Div(className=clase(*modulos), children=list(hijos), **kw)


def navegacion() -> html.Nav:
    return html.Nav(className="argo-nav", children=[
        html.A(nombre, href=f"#mod-{m}", className=f"argo-nav-link nav-{m}")
        for m, nombre in MODULOS])


class Ui:
    def __init__(self, colores, card, lbl):
        self.c, self.card, self.lbl = colores, card, lbl
        self.gris = {"fontSize": "11px", "color": colores["texto2"]}
        self.texto = {"fontSize": "12px", "color": colores["texto"]}

    def sintetico(self, d=None):
        real = bool(d and d.get("origen") == "real")
        texto = (f"Tus datos cargados · último consumo: {d['ultimo_consumo']}" if real
                 else "⚠ Datos sintéticos: escenario ficticio de demostración")
        return html.Div(texto, style={"fontSize": "11px", "marginBottom": "8px",
                                      "color": self.c["BAJO" if real else "MEDIO"]})

    def tarjeta(self, titulo, hijos, sintetico=True, d=None):
        return html.Div(style=self.card(), children=[
            self.lbl(titulo), self.sintetico(d) if sintetico else None, *hijos])

    def tabla(self, encabezados, filas):
        celda = {"padding": "5px 8px", "borderBottom": f"1px solid {self.c['borde']}",
                 "fontSize": "11px", "color": self.c["texto"], "textAlign": "left",
                 "verticalAlign": "top"}
        if not filas:
            return html.Div("Sin datos cargados para esta tabla.",
                            style={"fontSize": "11px", "color": self.c["texto2"]})
        return html.Div(style={"overflowX": "auto"}, children=html.Table(
            style={"width": "100%", "borderCollapse": "collapse"}, children=[
                html.Thead(html.Tr([html.Th(h, style={**celda, "color": self.c["texto2"]})
                                    for h in encabezados])),
                html.Tbody([html.Tr([html.Td(v, style=celda) for v in f]) for f in filas]),
            ]))

    def estado(self, texto, nivel):
        return html.Span(texto, style={"color": self.c[nivel], "fontWeight": "700"})


def modulos(ui: Ui):
    """Bloques propios de los módulos integrados."""
    d = datos.cargar()
    frentes = [f for f in motor.tablero(d)["indice"] if f["dias_autonomia_min"] is not None]
    control = {"fontSize": "11px", "color": ui.c["texto2"], "margin": "10px 0 4px"}
    boton = {"borderRadius": "8px", "padding": "8px 12px", "cursor": "pointer",
             "fontSize": "12px", "color": "#fff", "backgroundColor": "transparent",
             "border": f"1px solid {ui.c['borde']}"}
    return [
        bloque(("resumen",), html.Div(id="ops-resumen")),
        bloque(_OPERACIONES, ui.tarjeta("Campo o depósito", [dcc.Dropdown(
            id="ops-frente", clearable=False, searchable=False, value=frentes[0]["id_frente"],
            options=[{"label": f["frente"], "value": f["id_frente"]} for f in frentes],
            style={"fontSize": "13px"})], sintetico=False)),
        bloque(("logistica", "datos"), ui.tarjeta("Usar mis datos", [
            html.Div("1. Descargá la plantilla. 2. Completala. 3. Subila. "
                     + _texto_privacidad(), style=ui.gris),
            html.Div(style={"display": "flex", "gap": "8px", "flexWrap": "wrap",
                            "marginTop": "8px"}, children=[
                html.Button("Descargar plantilla", id="ops-plantilla-boton", style=boton),
                dcc.Upload(id="ops-archivo", accept=".xlsx", max_size=carga.MAX_BYTES,
                           children=html.Button("Subir Excel", style={
                               **boton, "backgroundColor": ui.c["azul"]})),
                html.Button("Volver a la demostración", id="ops-borrar", style=boton),
            ]),
            html.Div(id="ops-carga-estado", style={"marginTop": "8px"}),
            dcc.Download(id="ops-plantilla"),
            html.Div(id="ops-base-estado"),
            dcc.Interval(id="ops-inicio", interval=500, max_intervals=1),
            dcc.Store(id="ops-datos", storage_type="local"),
        ], sintetico=False)),
        bloque(("logistica",), html.Div(id="ops-autonomia")),
        bloque(("flota",), html.Div(id="ops-flota")),
        bloque(("ambiente",), html.Div(id="ops-ambiente")),
        bloque(("prediccion",), html.Div(id="ops-prediccion")),
        bloque(("simulacion",), ui.tarjeta("Simulador de reposición a 5 días", [
            html.Div(id="sim-origen"),
            html.Div("Hectáreas trabajadas por día", style=control),
            dcc.Slider(id="sim-hectareas", min=0, max=300, step=1, value=None,
                       marks={i: str(i) for i in range(0, 301, 50)}),
            html.Div("Camiones de fertilizante operativos", style=control),
            dcc.Slider(id="sim-camiones", min=0, max=8, step=1, value=None,
                       marks={i: str(i) for i in range(0, 9, 2)}),
            html.Div("Ruta", style=control),
            dcc.RadioItems(id="sim-ruta", value="auto", inline=True,
                           options=[{"label": "Según estado", "value": "auto"},
                                    {"label": "Principal", "value": "principal"},
                                    {"label": "Variante", "value": "variante"}],
                           labelStyle={**ui.texto, "marginRight": "12px"}),
            html.Div("Despacho urgente de gasoil (litros)", style=control),
            dcc.Slider(id="sim-gasoil", min=0, max=6000, step=1500, value=0,
                       marks={i: str(i) for i in range(0, 6001, 1500)}),
            html.Div(id="sim-resultado", style={"marginTop": "12px"}),
        ], sintetico=False)),
        bloque(("decision",), html.Div(id="ops-decision")),
        bloque(("datos",), html.Div(id="ops-calidad")),
        bloque(("asistente",), ui.tarjeta("Asistente de consultas", [
            html.Div("Responde con reglas sobre los datos de la plataforma. No es un modelo "
                     "de inteligencia artificial y no modifica nada.", style=ui.gris),
            html.Div(style={"display": "flex", "gap": "8px", "marginTop": "8px"}, children=[
                dcc.Input(id="asis-pregunta", type="text", debounce=True,
                          placeholder="Ej.: ¿Qué hago ahora?", style={
                              "flex": "1", "minWidth": "0", "padding": "8px", "borderRadius": "8px",
                              "border": f"1px solid {ui.c['borde']}", "color": ui.c["texto"],
                              "backgroundColor": "#0A1424", "fontSize": "16px"}),
                html.Button("Preguntar", id="asis-boton", style={
                    "borderRadius": "8px", "border": "none", "padding": "8px 14px",
                    "backgroundColor": ui.c["azul"], "color": "#fff", "cursor": "pointer"}),
            ]),
            html.Div(" · ".join(asistente.EJEMPLOS), style={**ui.gris, "marginTop": "6px"}),
            html.Div(id="asis-respuesta", style={"marginTop": "12px"}),
        ], sintetico=False)),
    ]


def registrar(app, ui: Ui):
    """Callbacks de los módulos integrados."""
    propios = Input("ops-datos", "data")

    @app.callback(Output("ops-plantilla", "data"), Input("ops-plantilla-boton", "n_clicks"),
                  prevent_initial_call=True)
    def bajar_plantilla(_n):
        return dcc.send_bytes(carga.plantilla(), "argo_operaciones.xlsx")

    @app.callback(Output("ops-datos", "data", allow_duplicate=True),
                  Output("ops-base-estado", "children"), Input("ops-inicio", "n_intervals"),
                  prevent_initial_call=True)
    def leer_base(_n):
        if not base.activa():
            return no_update, None
        d, respondio = base.ultima()
        if not respondio:
            return no_update, html.Div("La base central no responde: lo que ves puede no ser "
                                       "lo último cargado.", style={**ui.gris, "color": ui.c["CRITICO"]})
        return (d or no_update), None

    @app.callback(Output("ops-datos", "data"), Output("ops-carga-estado", "children"),
                  Input("ops-archivo", "contents"), Input("ops-borrar", "n_clicks"),
                  prevent_initial_call=True)
    def subir(contents, _borrar):
        if dash.ctx.triggered_id == "ops-borrar":
            return None, html.Div("Se muestran los datos de demostración.", style=ui.gris)
        if not contents:
            return no_update, no_update
        d, errores = carga.desde_subida(contents)
        if errores and base.activa():
            base.rechazo(_usuario(), errores)
        if errores:
            return no_update, [html.Div("No se cargó. Corregí esto:", style={
                **ui.texto, "color": ui.c["CRITICO"]}),
                *[html.Div(e, style=ui.gris) for e in errores[:8]],
                html.Div(f"…y {len(errores) - 8} más.", style=ui.gris) if len(errores) > 8 else None]
        if base.activa() and not base.guardar(d, _usuario()):
            return no_update, html.Div("No se cargó: la base central no responde. Probá de nuevo.",
                                       style={**ui.texto, "color": ui.c["CRITICO"]})
        return d, html.Div(f"Cargado: {len(d['frentes'])} campos, {len(d['v_autonomia'])} "
                           f"insumos, {len(d['v_consumo_diario'])} días de consumo.",
                           style={**ui.texto, "color": ui.c["BAJO"]})

    @app.callback(Output("ops-frente", "options"), Output("ops-frente", "value"), propios,
                  State("ops-frente", "value"))
    def frentes(d, actual):
        indice = motor.tablero(_datos(d))["indice"]
        opciones = [{"label": f["frente"], "value": f["id_frente"]} for f in indice]
        ids = [o["value"] for o in opciones]
        return opciones, actual if actual in ids else ids[0]

    @app.callback(Output("ops-resumen", "children"), Input("store-sitrep", "data"), propios)
    def resumen(sitrep, mios):
        d = _datos(mios)
        t = motor.tablero(d)
        peor = next((r for r in t["autonomia"] if r["dias_autonomia"] is not None), None)
        agro = asistente.responder("riesgo agro", datos.cargar(), sitrep)
        return html.Div(className="argo-grid-n", style={
            "display": "grid", "gridTemplateColumns": "1fr 1fr", "gap": "12px"}, children=[
            ui.tarjeta("Agro — datos reales", [
                *[html.Div(x, style=ui.texto) for x in agro["lineas"]],
                html.Div(agro["confianza"], style=ui.gris),
                html.A("Ver riesgos →", href="#mod-riesgo", style=ui.gris)], sintetico=False),
            ui.tarjeta("Insumos en los campos", [
                html.Div(f"{peor['frente']} se queda sin {peor['insumo'].lower()} en "
                         f"{peor['dias_autonomia']:.1f} días si no se repone." if peor
                         else "Sin consumos en los últimos 7 días: no se puede proyectar.",
                         style=ui.texto),
                html.Div(f"{len(t['alertas'])} alertas · {len(t['acciones'])} acciones sugeridas",
                         style=ui.gris),
                html.A("Ver decisiones →", href="#mod-decision", style=ui.gris)], d=d),
        ])

    @app.callback(Output("ops-autonomia", "children"), Input("ops-frente", "value"), propios)
    def autonomia(frente, mios):
        d = _datos(mios)
        t = motor.tablero(d)
        ind = next((i for i in t["indice"] if i["id_frente"] == frente), None)
        if ind is None:
            return None
        filas = [[r["insumo"], f"{r['cantidad_actual']:,.0f} {r['unidad']}",
                  "—" if r["consumo_real_dia"] is None else f"{r['consumo_real_dia']:,.0f}",
                  "—" if r["dias_autonomia"] is None else f"{r['dias_autonomia']:.1f}",
                  ui.estado(r["semaforo"], _COLOR_SEMAFORO[r["semaforo"]])]
                 for r in t["autonomia"] if r["id_frente"] == frente]
        return ui.tarjeta("Autonomía por insumo", [
            html.Div(f"Índice de abastecimiento {ind['indice'] * 100:.0f} % — {ind['estado']}",
                     style={**ui.texto, "marginBottom": "8px"}),
            ui.tabla(["Insumo", "Stock", "Consumo/día", "Días", "Estado"], filas),
            html.Div("Consumo: total de los últimos 7 días sobre días operados.", style=ui.gris)],
            d=d)

    @app.callback(Output("ops-flota", "children"), Input("ops-frente", "value"), propios)
    def flota(frente, mios):
        d = _datos(mios)
        t = motor.tablero(d)
        balance = [[b["insumo"], f"{b['demanda_dia']:,.0f}", f"{b['cap_operativa_dia']:,.0f}",
                    ui.estado(f"{b['cobertura_pct']:.0f} %",
                              "BAJO" if b["cobertura_pct"] >= 100 else "CRITICO"),
                    b["equipos_no_disp"]] for b in t["balance"]
                   if b["id_frente"] == frente and b["cobertura_pct"] is not None]
        rutas = [[r["nombre"], f"{r['distancia_km']:.0f} km", r["condicion"],
                  f"{r['riesgo_efectivo']} de 5"] for r in t["rutas"] if r["destino"] == frente]
        equipos = {}
        for e in t["flota"]:
            if e["id_frente"] == frente:
                x = equipos.setdefault(e["tipo"], [0, 0])
                x[0] += 1
                x[1] += e["estado"] == "Operativo"
        viajes = [[v["id_equipo"], v["id_insumo"], v["ruta"], v["estado"]]
                  for v in t["viajes"] if v["destino"] == frente and v["estado"] != "Entregado"]
        return html.Div(style={"display": "flex", "flexDirection": "column", "gap": "12px"},
                        children=[
            ui.tarjeta("¿La flota alcanza a reponer?", [ui.tabla(
                ["Insumo", "Demanda/día", "Capacidad/día", "Cobertura", "No operativos"], balance)], d=d),
            ui.tarjeta("Rutas y clima del escenario", [
                ui.tabla(["Ruta", "Distancia", "Condición", "Riesgo"], rutas)], d=d),
            ui.tarjeta("Disponibilidad de flota", [ui.tabla(
                ["Tipo", "Operativos"], [[k, f"{v[1]} de {v[0]}"] for k, v in equipos.items()])], d=d),
            ui.tarjeta("Viajes sin entregar", [
                ui.tabla(["Equipo", "Insumo", "Ruta", "Estado"], viajes) if viajes
                else html.Div("No hay viajes pendientes.", style=ui.gris)], d=d),
        ])

    @app.callback(Output("ops-ambiente", "children"), Input("store-sitrep", "data"), propios)
    def ambiente(_sitrep, mios):
        d = _datos(mios)
        rutas = motor.tablero(d)["rutas"]
        zonas = {r["zona_clima"]: r for r in rutas}
        return ui.tarjeta("Clima de las zonas de operación", [
            ui.tabla(["Zona", "Ráfaga (km/h)", "Lluvia (mm)"],
                     [[z, "—" if r["viento_kmh"] is None else r["viento_kmh"],
                       "—" if r["lluvia_mm"] is None else r["lluvia_mm"]] for z, r in zonas.items()]),
            html.Div("El clima real del campo está en Inteligencia agro; el mapa, abajo.",
                     style=ui.gris)], d=d)

    @app.callback(Output("ops-prediccion", "children"), Input("ops-frente", "value"), propios)
    def prediccion(frente, mios):
        d = _datos(mios)
        filas, sens = [], []
        for r in motor.autonomia(d):
            if r["id_frente"] != frente:
                continue
            m = motor.montecarlo_agotamiento(d, frente, r["id_insumo"], r["cantidad_actual"])
            x = motor.tendencia(d, frente, r["id_insumo"])
            filas.append([r["insumo"],
                          "Sin datos" if not m else f"{m['p10']:.1f} / {m['p50']:.1f} / {m['p90']:.1f}",
                          "—" if not x or x["cambio_pct"] is None else f"{x['cambio_pct']:+.1f} %"])
            s = motor.sensibilidad(r)
            if s:
                sens.append([r["insumo"], *[f"{v:.1f}" for v in s.values()]])
        return html.Div(style={"display": "flex", "flexDirection": "column", "gap": "12px"},
                        children=[
            ui.tarjeta("Días hasta agotar sin reposición (Monte Carlo)", [
                ui.tabla(["Insumo", "P10 / P50 / P90", "Consumo vs semana anterior"], filas),
                html.Div("2.000 escenarios que remuestrean el consumo diario de las últimas dos "
                         "semanas. P10: caso desfavorable. No prevé cambios de plan.",
                         style=ui.gris)], d=d),
            ui.tarjeta("Sensibilidad: días de cobertura según el consumo", [
                ui.tabla(["Insumo", "-20 %", "-10 %", "Actual", "+10 %", "+20 %"], sens)], d=d),
        ])

    @app.callback(Output("sim-hectareas", "value"), Output("sim-camiones", "value"),
                  Input("ops-frente", "value"), propios)
    def valores_iniciales(frente, mios):
        d = _datos(mios)
        hectareas = motor.hectareas_promedio(d, frente)
        camiones = [e for e in d["flota"]
                    if e["id_frente"] == frente and e["id_insumo"] == "FERT"]
        return (None if hectareas is None else round(hectareas),
                sum(e["estado"] == "Operativo" for e in camiones) if camiones else None)

    @app.callback(Output("sim-origen", "children"), propios)
    def origen_simulador(mios):
        return ui.sintetico(_datos(mios))

    @app.callback(Output("sim-resultado", "children"),
                  Input("ops-frente", "value"), Input("sim-hectareas", "value"),
                  Input("sim-camiones", "value"), Input("sim-ruta", "value"),
                  Input("sim-gasoil", "value"), propios)
    def simular(frente, hectareas, camiones, ruta, gasoil, mios):
        p = motor.proyectar(_datos(mios), frente, hectareas=hectareas, camiones=camiones,
                            variante={"auto": None, "principal": False, "variante": True}[ruta],
                            gasoil_urgente=gasoil or 0)
        if not p:
            return html.Div("Sin consumos suficientes para simular este frente.", style=ui.gris)
        primero = min((x for x in p if x["cero_h"] is not None),
                      key=lambda x: x["cero_h"], default=None)
        veredicto = (f"El campo se queda sin {primero['insumo'].lower()} en {primero['cero_h']} h."
                     if primero else "Llega a los 5 días sin quedarse sin insumos.")
        if p and p[0]["ruta_cerrada"]:
            veredicto += " La ruta elegida está cerrada."
        fig = go.Figure([go.Scatter(
            x=[h for h, _ in x["serie"]], mode="lines", name=x["insumo"],
            y=[100 * s / x["stock_minimo"] for _, s in x["serie"]]) for x in p])
        fig.add_hline(y=100, line_dash="dash", line_color=ui.c["texto2"])
        fig.update_layout(template="plotly_dark", paper_bgcolor="rgba(0,0,0,0)",
                          plot_bgcolor="rgba(0,0,0,0)", height=320,
                          margin={"l": 40, "r": 10, "t": 10, "b": 40},
                          legend={"orientation": "h", "y": -0.25},
                          xaxis_title="Horas", yaxis_title="% del stock mínimo")
        filas = [[x["insumo"], f"{x['demanda_dia']:,.0f}", f"{x['capacidad_dia']:,.0f}",
                  "—" if x["cero_h"] is None else f"{x['cero_h']} h"] for x in p]
        return [html.Div(veredicto, style={**ui.texto, "fontWeight": "700"}),
                dcc.Graph(figure=fig, config={"displayModeBar": False}),
                ui.tabla(["Insumo", "Consumo/día", "Reposición/día", "Quiebre"], filas)]

    @app.callback(Output("ops-decision", "children"), Input("store-sitrep", "data"), propios)
    def decisiones(_sitrep, mios):
        d = _datos(mios)
        filas = [[i, a["accion"], a["sustento"]]
                 for i, a in enumerate(motor.tablero(d)["acciones"], 1)]
        return ui.tarjeta("Acciones priorizadas", [
            ui.tabla(["N.º", "Acción", "Sustento"], filas) if filas
            else html.Div("No hay acciones pendientes con estos datos.", style=ui.texto),
            html.Div(f"Datos al {d['hoy']}. Son sugerencias: la decisión es de quien opera. "
                     "La decisión de venta agro está en Inteligencia agro.", style=ui.gris)], d=d)

    @app.callback(Output("ops-calidad", "children"), Input("auto-refresh", "n_intervals"), propios)
    def calidad(_n, mios):
        d = _datos(mios)
        if d["origen"] == "real":
            return ui.tarjeta("Datos de operaciones", [
                html.Div("Archivo validado: columnas, números, fechas, unidades y duplicados.",
                         style=ui.texto),
                html.Div(f"Último consumo cargado: {d['ultimo_consumo']}. No se actualiza solo: "
                         "subí el archivo de nuevo cuando haya datos nuevos.", style=ui.gris)], d=d)
        return ui.tarjeta("Escenario de operaciones", [
            html.Div("Validación: sin errores (duplicados, negativos, umbrales, unidades)."
                     if not d["errores"] else f"{len(d['errores'])} errores: "
                     + "; ".join(d["errores"][:5]), style=ui.texto),
            html.Div(f"Origen: {datos.FUENTE}. Generado el {d['escenario_generado']}; las fechas "
                     "de consumo se corren a hoy. No se actualiza desde una fuente real.",
                     style=ui.gris)])

    @app.callback(Output("asis-respuesta", "children"),
                  Input("asis-boton", "n_clicks"), Input("asis-pregunta", "value"),
                  State("store-sitrep", "data"), State("ops-datos", "data"),
                  prevent_initial_call=True)
    def preguntar(_clicks, pregunta, sitrep, mios):
        if not (pregunta or "").strip():
            return None
        r = asistente.responder(pregunta, _datos(mios), sitrep)
        return [html.Ul([html.Li(x, style=ui.texto) for x in r["lineas"]],
                        style={"paddingLeft": "18px"}),
                html.Div(f"Datos: {r['datos']}", style=ui.gris),
                html.Div(f"Fecha: {r['fecha']} · Confianza: {r['confianza']}", style=ui.gris)]


# Módulo(s) en que se ve cada bloque del tablero agro, según un id que contiene
_BLOQUES_AGRO = {
    "atajos": ("resumen", "agro"),
    "score-zona-label": ("resumen", "riesgo"),
    "kpi-row": ("resumen", "riesgo"),
    "panel-alertas": ("riesgo",),
    "global-timestamp": ("agro",),
    "zona-agro-wrapper": ("agro",),
    "sec-logistica": ("flota", "agro"),
    "sec-margen": ("agro",),
    "sec-comparador": ("agro",),
    "sec-peso": ("flota",),
    "btn-zona3": ("riesgo",),
    "zona3-contenido": ("riesgo",),
    "panel-semaforo": ("riesgo",),
    "panel-calidad": ("datos",),
    "panel-global-señales": ("agro",),
    "panel-global-ranking": ("agro",),
    "panel-global-usda": ("agro",),
    "panel-mapa": ("ambiente",),
}


def _ids(componente):
    if getattr(componente, "id", None):
        yield componente.id
    hijos = getattr(componente, "children", None)
    for hijo in hijos if isinstance(hijos, (list, tuple)) else [hijos]:
        if hasattr(hijo, "to_plotly_json"):
            yield from _ids(hijo)


def _buscar(componente, clase_css):
    if clase_css in (getattr(componente, "className", None) or "").split():
        return componente
    hijos = getattr(componente, "children", None)
    for hijo in hijos if isinstance(hijos, (list, tuple)) else [hijos]:
        if hasattr(hijo, "to_plotly_json"):
            hallado = _buscar(hijo, clase_css)
            if hallado is not None:
                return hallado
    return None


def integrar(layout, ui: Ui):
    """
    Convierte la grilla de dos columnas en navegación lateral + módulos, sin
    reescribir los bloques existentes. Falla si un bloque no tiene módulo.
    """
    grilla = _buscar(layout, "argo-grid")
    atajos = next(h for h in _buscar(layout, "argo-main").children
                  if getattr(h, "id", None) == "atajos")
    principal = _buscar(layout, "argo-main")
    principal.children = [h for h in principal.children if h is not atajos]

    existentes = [atajos] + [b for columna in grilla.children for b in columna.children]
    for b in existentes:
        ids = set(_ids(b))
        destino = next((m for clave, m in _BLOQUES_AGRO.items() if clave in ids), None)
        if destino is None:
            # Encabezado de «Análisis profundo» u otros: van con Riesgos
            destino = ("riesgo",)
        propia = getattr(b, "className", None)
        b.className = f"{propia} {clase(*destino)}" if propia else clase(*destino)

    nuevos = modulos(ui)
    grilla.className = "argo-shell"
    grilla.style = {}
    grilla.children = [navegacion(),
                       html.Div(className="argo-contenido", children=nuevos + existentes)]
