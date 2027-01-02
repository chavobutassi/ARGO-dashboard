"""
ARGO — Conector Agropecuario Detallado
=======================================
Módulo especializado para análisis de decisiones en el agro argentino.
Complementa connectors.py sin reemplazarlo.

Fuentes 100% gratuitas, sin API key:

  - MATBA-ROFEX API    → precios de futuros soja, maíz, trigo
  - Bolsa de Cereales  → condición de cultivos y estimaciones
  - Open-Meteo         → clima agroclimático por zona
  - SMN                → pronóstico extendido (heladas, lluvias)
  - BCRA               → tipo de cambio + brecha
  - datos.gob.ar       → precios de insumos, fletes por zona
  - Yahoo Finance      → CBOT (Chicago) para comparar con Rosario

Uso básico:
    from data.connectors_agro import ConectorAgro
    agro = ConectorAgro()
    snapshot = agro.snapshot_agro(lat=-33.0, lon=-63.0, zona="Córdoba")
    decision = agro.score_decision_venta(snapshot)
    print(decision["recomendacion"])  # "VENDER" | "ESPERAR" | "ATENCION"
"""

import logging
import os
from datetime import datetime, timedelta
from typing import Optional

import requests
import urllib3
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

from data import mercado_programado
from data.clima_programado import respuesta_guardada, solo_pronostico
from data.connectors import consultar_gasoil
from data.retenciones import retenciones_vigentes
from data.unidades import FACTOR_CENTAVOS_BU_A_USD_TN, es_plausible

log = logging.getLogger("argo.agro")

# Origen de cada dato mostrado en el panel
ORIGEN_VIVO = "en vivo"
ORIGEN_MANUAL = "manual"
ORIGEN_SIN_DATO = "sin dato"

# Las retenciones por defecto salen del cronograma vigente (data/retenciones.py)
# y se pueden reemplazar desde el panel ("Valores manuales").

# API MATBA-ROFEX v2: requiere usuario/contraseña propios (registro + permisos
# pedidos a investigacion@matbarofex.com.ar). Se leen de variables de entorno.
MATBA_BASE = "https://api.matbarofex.com.ar/v2"
MATBA_SIMBOLOS = {          # índices continuos de futuros, en USD/tn
    "soja":  "I.SOJA",
    "maiz":  "I.MAIZ",
    "trigo": "I.TRIGO",
}

# ── Calibración del score de decisión de venta ───────────────
# Criterio: nada depende de un nivel absoluto "a ojo" que envejece (precios en
# USD, dólar nominal, fletes en ARS). Cada factor compara contra una referencia
# que el propio dato aporta:
#   - Precio:  posición (percentil) del precio CBOT en sus últimos 12 meses.
#   - Brecha:  precio Rosario vs paridad de exportación = CBOT × (1 − retención).
#              El gap CBOT−Rosario es estructural (retenciones + base), así que
#              se mide contra esa paridad y reacciona si cambian las retenciones.
#   - Ventana: pronóstico a 7 días (lluvia/helada).
#   - Flete:   % del precio neto; usa el flete vigente que cargue el usuario.
#   - Tipo de cambio: solo informativo (un dólar nominal alto no dice si
#     conviene vender o esperar).
# Cada banda es (umbral, fracción del peso del factor).
PESOS_SCORE = {"precio": 30, "brecha": 20, "ventana": 25, "flete": 25}   # suma 100
PERCENTIL_BANDAS = ((70, 1.0), (40, 0.6), (20, 0.3))      # resto → 0
PARIDAD_BANDAS = ((1.05, 1.0), (0.95, 0.5))               # resto → 0.1
FLETE_PCT_BANDAS = ((8, 1.0), (12, 0.6), (18, 0.3))       # % del neto; resto → 0
MIN_DIAS_HISTORIA = 120                                   # ruedas mínimas para el percentil

# Puntos mínimos (de 100) con dato real para emitir VENDER/ESPERAR/ATENCION
COBERTURA_MINIMA_PTS = 50
COBERTURA_PARA_RECOMENDAR_PTS = 70   # con menos, el resultado es PRELIMINAR

# Valores que el usuario puede cargar a mano (tienen prioridad sobre la API)
CLAVES_MANUALES = (
    "soja_rosario_usd_tn",
    "maiz_rosario_usd_tn",
    "trigo_rosario_usd_tn",
    "usd_oficial_ars",
    "gasoil_ars_litro",
    "flete_ars_tn",
    "lluvia_acumulada_7d_mm",
    "ret_soja_pct",
    "ret_maiz_pct",
    "ret_trigo_pct",
    "ret_girasol_pct",
)


def limpiar_manuales(manuales: Optional[dict]) -> dict:
    """
    Normaliza los valores manuales: descarta vacíos, no numéricos y valores
    imposibles (precios/tipo de cambio/gasoil deben ser > 0; lluvia >= 0).
    """
    limpios: dict = {}
    for clave in CLAVES_MANUALES:
        crudo = (manuales or {}).get(clave)
        if crudo in (None, ""):
            continue
        try:
            valor = float(crudo)
        except (TypeError, ValueError):
            continue
        if clave.startswith("ret_"):
            minimo_ok = 0 <= valor <= 100          # porcentaje
        elif clave == "lluvia_acumulada_7d_mm":
            minimo_ok = valor >= 0
        else:
            minimo_ok = valor > 0
        if minimo_ok and valor == valor:  # descarta NaN
            limpios[clave] = valor
    return limpios

TIMEOUT = 10
HEADERS = {"User-Agent": "ARGO-AgroConnector/1.0"}

# ── Zonas agroclimáticas principales de Argentina ─────────────
ZONAS_AGRO = {
    "pampa_humeda":    {"lat": -34.0, "lon": -61.0, "label": "Pampa Húmeda"},
    "cordoba_sur":     {"lat": -33.5, "lon": -63.5, "label": "Córdoba Sur"},
    "santa_fe_centro": {"lat": -31.5, "lon": -61.5, "label": "Santa Fe Centro"},
    "entre_rios":      {"lat": -32.0, "lon": -58.5, "label": "Entre Ríos"},
    "buenos_aires_n":  {"lat": -35.0, "lon": -60.0, "label": "Buenos Aires Norte"},
    "la_pampa":        {"lat": -37.0, "lon": -64.0, "label": "La Pampa"},
    "chaco":           {"lat": -27.0, "lon": -61.0, "label": "Chaco"},
}

# ── Plantas acopiadoras por zona (distancia referencial) ──────
PLANTAS_REFERENCIA = {
    "Rosario":      {"lat": -32.95, "lon": -60.64, "empresas": ["Cargill", "Bunge", "Dreyfus", "ACA", "Cofco"]},
    "Bahia_Blanca": {"lat": -38.72, "lon": -62.27, "empresas": ["Toepfer", "ACA", "Cargill"]},
    "Quequen":      {"lat": -38.59, "lon": -58.71, "empresas": ["Bunge", "ACA"]},
    "Villa_Constitucion": {"lat": -33.23, "lon": -60.33, "empresas": ["Dreyfus", "Molinos"]},
}


class ConectorAgro:
    """
    Conector especializado en datos agropecuarios para Argentina.
    Diseñado para alimentar el módulo de decisión de venta de ARGO.
    """

    def __init__(self, cache_minutos: int = 30):
        self._cache: dict = {}
        self._cache_minutos = cache_minutos

    # ── PRECIOS GRANOS — MATBA-ROFEX ──────────────────────────

    def _matba_token(self) -> Optional[str]:
        """
        Token de acceso de la API MATBA-ROFEX (válido hasta 24 h).
        Credenciales en las variables de entorno MATBA_USER y MATBA_PASSWORD.
        """
        entry = self._cache.get("matba_token")
        if entry and datetime.now() - entry["ts"] < timedelta(hours=23):
            return entry["datos"]

        usuario = os.environ.get("MATBA_USER")
        clave = os.environ.get("MATBA_PASSWORD")
        if not usuario or not clave:
            return None

        resp = requests.post(
            f"{MATBA_BASE}/token/",
            json={"username": usuario, "password": clave},
            timeout=TIMEOUT, headers=HEADERS,
        )
        resp.raise_for_status()
        cuerpo = resp.json()
        token = cuerpo.get("access") or cuerpo.get("access_token")
        if not token:
            raise ValueError("respuesta de token sin campo de acceso")
        self._cache["matba_token"] = {"datos": token, "ts": datetime.now()}
        return token

    def precios_futuros_matba(self) -> dict:
        """
        Índices continuos de futuros de granos de MATBA-ROFEX (USD/tn):
        I.SOJA, I.MAIZ, I.TRIGO. Es una referencia de futuros ponderada por
        vencimiento, no el precio pizarra disponible.

        Requiere credenciales propias en MATBA_USER / MATBA_PASSWORD
        (documentación: matbarofex.com.ar/Indices-mtr/documentacion).
        Sin credenciales o con error → sin dato (se puede cargar a mano).
        """
        clave = "matba_futuros"
        if cached := self._from_cache(clave):
            return cached

        try:
            token = self._matba_token()
            if token is None:
                log.info("MATBA-ROFEX sin credenciales (MATBA_USER / MATBA_PASSWORD)")
                return self._sin_precios_rosario("sin credenciales MATBA-ROFEX")

            datos: dict = {
                "timestamp": datetime.now().isoformat(),
                "fuente": "MATBA-ROFEX índice continuo de futuros",
            }
            for grano, simbolo in MATBA_SIMBOLOS.items():
                resp = requests.get(
                    f"{MATBA_BASE}/symbol/{simbolo}",
                    timeout=TIMEOUT,
                    headers={**HEADERS, "Authorization": f"Bearer {token}"},
                )
                if resp.status_code == 401:
                    self._cache.pop("matba_token", None)   # token vencido
                resp.raise_for_status()
                valor = resp.json().get("indexValue")
                if valor:
                    datos[f"{grano}_rosario_usd_tn"] = float(valor)

            if not any(k.endswith("_rosario_usd_tn") for k in datos):
                return self._sin_precios_rosario("MATBA-ROFEX sin valores")
            self._to_cache(clave, datos)
            log.info(f"MATBA-ROFEX OK — soja: {datos.get('soja_rosario_usd_tn')} USD/tn")
            return datos

        except Exception as e:
            # Sin valores inventados: el panel muestra "N/D" o el valor manual.
            log.warning(f"MATBA-ROFEX no disponible ({e}) — sin precio Rosario en vivo")
            return self._sin_precios_rosario(str(e))

    def precios_cbot_chicago(self) -> dict:
        """
        Precios de referencia Chicago (CBOT) vía Yahoo Finance, en USD/tn, con
        la posición del precio actual en el rango de los últimos 12 meses
        (`<grano>_percentil_12m`, 0-100).
        """
        clave = "cbot_chicago"
        if cached := self._from_cache(clave):
            return cached

        # Yahoo cotiza CBOT en centavos/bushel; el factor lo lleva a USD/tn
        # (ver data/unidades.py).
        simbolos = {
            "ZS=F": ("soja",  "soja_chicago_usd_tn"),
            "ZC=F": ("maiz",  "maiz_chicago_usd_tn"),
            "ZW=F": ("trigo", "trigo_chicago_usd_tn"),
        }

        datos: dict = {"timestamp": datetime.now().isoformat()}

        for simbolo, (grano, nombre) in simbolos.items():
            try:
                cuerpo = mercado_programado.respuesta_guardada(simbolo)
                if cuerpo is None:
                    resp = requests.get(mercado_programado.url_yahoo(simbolo),
                                        timeout=TIMEOUT, headers=HEADERS)
                    resp.raise_for_status()
                    cuerpo = resp.json()
                resultado = cuerpo["chart"]["result"][0]
                factor = FACTOR_CENTAVOS_BU_A_USD_TN[grano]
                precio = round(resultado["meta"]["regularMarketPrice"] * factor, 2)
                if not es_plausible(grano, precio):
                    continue
                datos[nombre] = precio

                cierres = [
                    c * factor
                    for c in (resultado.get("indicators", {}).get("quote") or [{}])[0].get("close", [])
                    if c
                ]
                if len(cierres) >= MIN_DIAS_HISTORIA:
                    por_debajo = sum(1 for c in cierres if c <= precio)
                    datos[f"{grano}_percentil_12m"] = round(por_debajo / len(cierres) * 100, 1)
                    datos[f"{grano}_min_12m"] = round(min(cierres), 2)
                    datos[f"{grano}_max_12m"] = round(max(cierres), 2)
            except Exception as e:
                log.warning(f"CBOT {nombre} no disponible ({e})")

        datos["fuente"] = "Yahoo Finance / CBOT Chicago"
        self._to_cache(clave, datos)
        return datos

    def brecha_chicago_rosario(
        self,
        cbot: Optional[dict] = None,
        matba: Optional[dict] = None,
        retenciones: Optional[dict] = None,
    ) -> dict:
        """
        Compara Rosario con Chicago.

        - `brecha_*`: diferencia simple Chicago − Rosario (informativa; es
          estructuralmente positiva por retenciones y base).
        - `paridad_*` / `ratio_paridad_*`: paridad de exportación
          CBOT × (1 − retención) y Rosario / paridad. Un ratio ≥ 1 indica que
          Rosario no está descontado más allá de lo que explican las retenciones.

        Acepta `cbot`, `matba` y `retenciones` ya resueltos (p. ej. con valores
        manuales); si no se pasan, consulta/usa los valores por defecto.
        """
        cbot = cbot if cbot is not None else self.precios_cbot_chicago()
        matba = matba if matba is not None else self.precios_futuros_matba()
        retenciones = retenciones or retenciones_vigentes()

        resultado = {"timestamp": datetime.now().isoformat()}

        for grano in ("soja", "maiz", "trigo"):
            chicago  = cbot.get(f"{grano}_chicago_usd_tn")
            rosario  = matba.get(f"{grano}_rosario_usd_tn")
            if chicago and rosario:
                brecha = round(chicago - rosario, 2)
                resultado[f"brecha_{grano}_usd_tn"] = brecha
                resultado[f"brecha_{grano}_pct"] = round((brecha / chicago) * 100, 1)
                paridad = chicago * (1 - retenciones.get(grano, 0))
                resultado[f"paridad_{grano}_usd_tn"] = round(paridad, 2)
                resultado[f"ratio_paridad_{grano}"] = round(rosario / paridad, 3)

        return resultado

    # ── TIPO DE CAMBIO Y RETENCIONES ─────────────────────────

    def tipo_cambio_y_retenciones(
        self,
        tc_manual: Optional[float] = None,
        cbot: Optional[dict] = None,
        retenciones_manual: Optional[dict] = None,
    ) -> dict:
        """
        Tipo de cambio oficial + retenciones vigentes por cultivo.
        Permite calcular el precio neto en pesos que recibe el productor.

        Origen del tipo de cambio (`origen`):
          - "manual":   `tc_manual` informado por el usuario (tiene prioridad)
          - "en vivo":  dolarapi.com
          - "sin dato": la API falló y no hay valor manual → `usd_oficial_ars` = None
        """
        clave = "tc_retenciones"
        retenciones_manual = retenciones_manual or {}
        usa_cache = tc_manual is None and not retenciones_manual
        if tc_manual is None:
            if usa_cache and (cached := self._from_cache(clave)):
                return cached
            try:
                url = "https://dolarapi.com/v1/dolares/oficial"
                resp = requests.get(url, timeout=TIMEOUT, headers=HEADERS)
                resp.raise_for_status()
                data = resp.json()
                tc_oficial = round((float(data["compra"]) + float(data["venta"])) / 2, 2)
                origen = ORIGEN_VIVO
            except Exception as e:
                log.warning(f"Tipo de cambio no disponible ({e}) — sin dato")
                tc_oficial, origen = None, ORIGEN_SIN_DATO
        else:
            tc_oficial, origen = round(float(tc_manual), 2), ORIGEN_MANUAL

        # Retenciones: valores por defecto del código, reemplazables a mano (en %)
        retenciones = retenciones_vigentes()
        for grano in retenciones:
            if f"ret_{grano}_pct" in retenciones_manual:
                retenciones[grano] = retenciones_manual[f"ret_{grano}_pct"] / 100
        origen_ret = {
            g: (ORIGEN_MANUAL if f"ret_{g}_pct" in retenciones_manual else "referencia")
            for g in retenciones
        }

        datos = {
            "usd_oficial_ars":  tc_oficial,
            "origen":           origen,
            "retenciones":      retenciones,
            "origen_retenciones": origen_ret,
            "timestamp":        datetime.now().isoformat(),
            "fuente":           "dolarapi.com (oficial) + retenciones (Decreto 423/2026)",
            "nota":             "Verificar retenciones ante cambios de política",
        }

        # Precio neto estimado en ARS por tonelada para cada cultivo
        # usando precios CBOT como referencia (solo si hay tipo de cambio)
        if tc_oficial:
            cbot = cbot if cbot is not None else self.precios_cbot_chicago()
            for grano, retencion in retenciones.items():
                precio_usd = cbot.get(f"{grano}_chicago_usd_tn")
                if precio_usd:
                    precio_neto_usd = precio_usd * (1 - retencion)
                    datos[f"{grano}_precio_neto_ars_tn"] = round(
                        precio_neto_usd * tc_oficial, 0
                    )

        if usa_cache and origen == ORIGEN_VIVO:
            self._to_cache(clave, datos)
        return datos

    # ── CLIMA AGROCLIMÁTICO ───────────────────────────────────

    def clima_agro(
        self,
        lat: float = -33.0,
        lon: float = -63.0,
        zona: str = "Córdoba",
    ) -> dict:
        """
        Variables climáticas relevantes para decisiones agropecuarias.
        Incluye pronóstico a 7 días para ventana de cosecha/siembra.
        """
        clave = f"clima_agro_{lat}_{lon}"
        if cached := self._from_cache(clave):
            return cached

        try:
            url = (
                "https://api.open-meteo.com/v1/forecast"
                f"?latitude={lat}&longitude={lon}"
                "&current=temperature_2m,precipitation,wind_speed_10m,"
                "weather_code,relative_humidity_2m,soil_moisture_0_to_1cm"
                "&daily=precipitation_sum,temperature_2m_max,temperature_2m_min,"
                "et0_fao_evapotranspiration,precipitation_probability_max"
                "&forecast_days=7"
                "&timezone=America/Argentina/Buenos_Aires"
            )
            guardada = respuesta_guardada(lat, lon)
            if guardada is not None:
                raw = solo_pronostico(guardada)
            else:
                resp = requests.get(url, timeout=TIMEOUT, headers=HEADERS)
                resp.raise_for_status()
                raw = resp.json()

            curr = raw["current"]
            daily = raw["daily"]

            # Precipitación acumulada próximos 7 días
            lluvia_7d = sum(
                v for v in daily.get("precipitation_sum", []) if v is not None
            )

            # Días con helada (temp mínima < 0°C)
            dias_helada = sum(
                1 for v in daily.get("temperature_2m_min", [])
                if v is not None and v < 0
            )

            # Evapotranspiración acumulada 7 días
            et0_7d = sum(
                v for v in daily.get("et0_fao_evapotranspiration", [])
                if v is not None
            )

            # Días con alta probabilidad de lluvia (>60%)
            dias_lluvia = sum(
                1 for v in daily.get("precipitation_probability_max", [])
                if v is not None and v > 60
            )

            datos = {
                "zona":                   zona,
                "lat":                    lat,
                "lon":                    lon,
                "temperatura_c":          curr["temperature_2m"],
                "humedad_pct":            curr["relative_humidity_2m"],
                "precipitacion_mm":       curr["precipitation"],
                "viento_kmh":             curr["wind_speed_10m"],
                "lluvia_acumulada_7d_mm": round(lluvia_7d, 1),
                "dias_con_lluvia_7d":     dias_lluvia,
                "dias_helada_7d":         dias_helada,
                "evapotranspiracion_7d":  round(et0_7d, 1),
                "ventana_cosecha_ok":     dias_lluvia <= 2 and dias_helada == 0,
                "alerta_helada":          dias_helada > 0,
                "alerta_sequia":          lluvia_7d < 5 and curr["relative_humidity_2m"] < 40,
                "timestamp":              curr["time"],
                "fuente":                 "Open-Meteo (pronóstico 7d)",
                "origen_lluvia":          (f"pronóstico · {curr['time'][11:16]}"
                                           if guardada is not None else ORIGEN_VIVO),
            }

            self._to_cache(clave, datos)
            log.info(f"Clima agro OK — {zona}: lluvia 7d={lluvia_7d}mm, heladas={dias_helada}d")
            return datos

        except Exception as e:
            log.warning(f"Clima agro no disponible ({e}) — sin dato")
            return self._sin_clima_agro(zona)

    # ── LOGÍSTICA Y FLETES ────────────────────────────────────

    def costos_logisticos(self) -> dict:
        """
        Precios de referencia de flete por zona y gasoil.
        Fuente: datos.gob.ar / SEPA para combustible.
        Fletes: valores de referencia por zona (actualizar mensualmente).
        """
        clave = "logistica"
        if cached := self._from_cache(clave):
            return cached

        try:
            gasoil_ars, _periodo = consultar_gasoil()
            origen_gasoil = ORIGEN_VIVO
        except Exception as e:
            log.warning(f"Gasoil no disponible ({e}) — sin dato")
            gasoil_ars, origen_gasoil = None, ORIGEN_SIN_DATO

        # Fletes de referencia por zona (ARS/tn) — actualizar mensualmente
        # Valores aproximados para distancias típicas a puerto Rosario
        fletes_referencia = {
            "pampa_humeda":    {"ars_tn": 18000, "km_aprox": 250},
            "cordoba_sur":     {"ars_tn": 22000, "km_aprox": 320},
            "santa_fe_centro": {"ars_tn": 15000, "km_aprox": 180},
            "entre_rios":      {"ars_tn": 20000, "km_aprox": 280},
            "buenos_aires_n":  {"ars_tn": 16000, "km_aprox": 200},
            "la_pampa":        {"ars_tn": 28000, "km_aprox": 400},
            "chaco":           {"ars_tn": 35000, "km_aprox": 500},
        }

        datos = {
            "gasoil_ars_litro":    gasoil_ars,
            "origen_gasoil":       origen_gasoil,
            "fletes":              fletes_referencia,
            "plantas_referencia":  PLANTAS_REFERENCIA,
            "timestamp":           datetime.now().isoformat(),
            "fuente":              "SEPA + valores de referencia por zona",
            "nota":                "Los fletes de referencia están desactualizados y no puntúan: cargar el flete vigente en Valores manuales.",
        }

        if origen_gasoil == ORIGEN_VIVO:   # no cachear el "sin dato"
            self._to_cache(clave, datos)
        return datos

    # ── CONDICIÓN DE CULTIVOS ─────────────────────────────────

    def condicion_cultivos_bcr(self) -> dict:
        """
        Estimaciones de producción y condición de cultivos.
        Fuente: Bolsa de Cereales de Rosario (BCR) — datos públicos.
        """
        clave = "condicion_cultivos"
        if cached := self._from_cache(clave):
            return cached

        try:
            # BCR publica informes en formato JSON accesible
            url = "https://www.bcr.com.ar/es/mercados/investigacion-y-desarrollo/estadisticas/granos-argentinos"
            resp = requests.get(url, timeout=TIMEOUT, headers=HEADERS)
            # Si la respuesta es HTML (informe), extraemos lo que podemos
            datos = {
                "fuente": "BCR — Bolsa de Cereales de Rosario",
                "url_referencia": url,
                "timestamp": datetime.now().isoformat(),
                "nota": "Consultar informe semanal para condición actualizada",
            }
            self._to_cache(clave, datos)
            return datos

        except Exception as e:
            log.warning(f"BCR no disponible ({e})")
            return {
                "fuente": "fallback",
                "timestamp": datetime.now().isoformat(),
            }

    # ── SCORE DE DECISIÓN DE VENTA ────────────────────────────

    def score_decision_venta(
        self,
        snapshot: dict,
        grano: str = "soja",
        zona: str = "pampa_humeda",
    ) -> dict:
        """
        Motor de decisión: ¿conviene vender ahora, esperar o alertar?

        Evalúa:
          - Precio actual vs histórico (posición relativa)
          - Tipo de cambio y retenciones (precio neto ARS)
          - Capacidad de almacenamiento
          - Clima: ventana logística disponible
          - Costo de oportunidad financiero

        Retorna:
          score: 0-100 (100 = condiciones óptimas para vender)
          recomendacion: "VENDER" | "ESPERAR" | "ATENCION"
          factores: detalle de cada variable evaluada
        """
        factores = []
        score = 0
        max_score = 0

        clima  = snapshot.get("clima", {})
        precios = snapshot.get("precios", {})
        chicago = snapshot.get("precios_chicago", {})
        tc     = snapshot.get("tipo_cambio", {})
        logistica = snapshot.get("logistica", {})
        brecha = snapshot.get("brecha_chicago_rosario", {})

        def _banda(valor, bandas, resto):
            """Fracción del peso según la primera banda (umbral, fracción) alcanzada."""
            for umbral, fraccion in bandas:
                if valor >= umbral:
                    return fraccion
            return resto

        def _sin_dato(nombre: str, motivo: str):
            """Factor sin dato: no suma puntos ni cuenta en el máximo."""
            factores.append({
                "factor": nombre, "valor": "N/D",
                "puntos": "N/D", "estado": motivo,
            })

        def _puntuar(nombre, peso, fraccion, valor, estado, **extra):
            nonlocal score, max_score
            pts = round(peso * fraccion)
            max_score += peso
            score += pts
            factores.append({"factor": nombre, "valor": valor,
                             "puntos": f"{pts}/{peso}", "estado": estado, **extra})

        # ── Factor 1: Precio — posición en los últimos 12 meses ───
        pct = chicago.get(f"{grano}_percentil_12m")
        if pct is None:
            _sin_dato("Precio de mercado (12 meses)",
                      "Sin historia de 12 meses del precio CBOT")
        else:
            fr = _banda(pct, PERCENTIL_BANDAS, 0.0)
            estado = ("Precio en el tramo alto del último año — favorable para vender" if fr == 1.0 else
                      "Precio en zona media-alta del último año" if fr >= 0.6 else
                      "Precio en zona media-baja del último año — evaluar esperar" if fr > 0 else
                      "Precio en el tramo bajo del último año — desfavorable para vender")
            _puntuar("Precio de mercado (12 meses)", PESOS_SCORE["precio"], fr,
                     f"CBOT USD {chicago.get(f'{grano}_chicago_usd_tn')}/tn · percentil {pct:.0f} "
                     f"(rango USD {chicago.get(f'{grano}_min_12m')}–{chicago.get(f'{grano}_max_12m')})",
                     estado)

        # ── Tipo de cambio: informativo, no puntúa ────────────
        tc_actual = tc.get("usd_oficial_ars")
        precio_neto_ars = tc.get(f"{grano}_precio_neto_ars_tn", 0)
        if tc_actual is None:
            _sin_dato("Tipo de cambio", "Sin tipo de cambio — cargar valor manual")
        else:
            factores.append({
                "factor": "Tipo de cambio",
                "valor": f"${tc_actual} ARS/USD",
                "precio_neto": f"${precio_neto_ars:,.0f} ARS/tn" if precio_neto_ars else "N/D",
                "puntos": "info",
                "estado": "Informativo: un dólar nominal alto no indica si conviene vender o esperar",
            })

        # ── Factor 3: Ventana logística (7 días) ──────────────
        ventana_ok = clima.get("ventana_cosecha_ok")
        dias_lluvia = clima.get("dias_con_lluvia_7d")
        dias_helada = clima.get("dias_helada_7d")

        if ventana_ok is None or dias_lluvia is None or dias_helada is None:
            _sin_dato("Ventana logística (7 días)", "Sin pronóstico climático disponible")
        else:
            if ventana_ok:
                fr, estado = 1.0, "Ventana logística abierta — buenas condiciones"
            elif dias_lluvia <= 3 and dias_helada == 0:
                fr, estado = 0.6, "Condiciones aceptables"
            elif dias_helada > 0:
                fr, estado = 0.2, f"Alerta: {dias_helada} días con helada proyectados"
            else:
                fr, estado = 0.3, f"{dias_lluvia} días con lluvia — posible corte de rutas"
            _puntuar("Ventana logística (7 días)", PESOS_SCORE["ventana"], fr,
                     f"{dias_lluvia}d lluvia / {dias_helada}d helada", estado)

        # ── Factor 4: Rosario vs paridad de exportación ───────
        ratio = brecha.get(f"ratio_paridad_{grano}")
        if ratio is None:
            _sin_dato("Rosario vs paridad de exportación",
                      "Requiere precio Rosario y Chicago — cargar Rosario manual")
        else:
            fr = _banda(ratio, PARIDAD_BANDAS, 0.1)
            estado = ("Rosario por encima de la paridad — precio local competitivo" if fr == 1.0 else
                      "Rosario cerca de la paridad" if fr == 0.5 else
                      "Rosario descontado frente a la paridad — conviene esperar")
            _puntuar("Rosario vs paridad de exportación", PESOS_SCORE["brecha"], fr,
                     f"USD {precios.get(f'{grano}_rosario_usd_tn')} vs paridad "
                     f"USD {brecha.get(f'paridad_{grano}_usd_tn')} ({(ratio - 1) * 100:+.0f}%)",
                     estado)

        # ── Factor 5: Costo logístico (flete vigente cargado) ──
        gasoil = logistica.get("gasoil_ars_litro")
        gasoil_txt = f"${gasoil}/litro" if gasoil is not None else "N/D"
        flete = logistica.get("flete_ars_tn")

        if flete is None:
            _sin_dato("Costo logístico",
                      "Cargar el flete vigente a puerto (ARS/tn) para evaluarlo")
        elif not precio_neto_ars or precio_neto_ars <= 0:
            _sin_dato("Costo logístico",
                      "Requiere tipo de cambio y precio de referencia")
        else:
            flete_pct = (flete / precio_neto_ars) * 100
            fr = 1.0
            for umbral, fraccion in FLETE_PCT_BANDAS:
                if flete_pct < umbral:
                    fr = fraccion
                    break
            else:
                fr = 0.0
            estado = ("Costo logístico bajo — margen amplio" if fr == 1.0 else
                      "Costo logístico moderado" if fr == 0.6 else
                      "Costo logístico elevado — ajustar márgenes" if fr == 0.3 else
                      "Costo logístico crítico — evaluar destino alternativo")
            _puntuar("Costo logístico", PESOS_SCORE["flete"], fr,
                     f"${flete:,.0f} ARS/tn ({flete_pct:.1f}% del precio neto)", estado,
                     gasoil=gasoil_txt)

        # ── Recomendación final ────────────────────────────────
        score_pct = round((score / max_score) * 100) if max_score else 0

        if max_score < COBERTURA_MINIMA_PTS:
            # Con tan pocos factores evaluables una recomendación sería ruido.
            score_pct = 0
            recomendacion = "SIN DATOS"
            color = "#888780"
            descripcion = (
                f"Datos insuficientes para recomendar ({max_score}/100 puntos evaluables). "
                "Cargá valores manuales o reintentá más tarde."
            )
        elif max_score < COBERTURA_PARA_RECOMENDAR_PTS:
            # Alcanza para mostrar el puntaje, no para recomendar una acción
            recomendacion = "PRELIMINAR"
            color = "#888780"
            descripcion = (
                "Información insuficiente para recomendar vender o esperar "
                f"(se requieren {COBERTURA_PARA_RECOMENDAR_PTS}/100 puntos evaluados)."
            )
        elif score_pct >= 70:
            recomendacion = "VENDER"
            color = "#639922"
            # Solo se nombra lo que efectivamente puntuó
            evaluados = [f["factor"] for f in factores if "/" in str(f["puntos"]) and f["puntos"] != "N/D"]
            descripcion = f"Condiciones favorables según: {', '.join(evaluados).lower()}."
        elif score_pct >= 45:
            recomendacion = "ESPERAR"
            color = "#BA7517"
            descripcion = "Condiciones mixtas. Monitorear precio y ventana climática antes de decidir."
        else:
            recomendacion = "ATENCION"
            color = "#E24B4A"
            descripcion = "Condiciones desfavorables. Revisar cobertura y capacidad de almacenamiento."

        if COBERTURA_MINIMA_PTS <= max_score < 100:
            descripcion += (
                f" Evaluado con {max_score}/100 puntos posibles: "
                "faltan datos (ver factores N/D)."
            )

        return {
            "grano":          grano,
            "zona":           zona,
            "score":          score_pct,
            "recomendacion":  recomendacion,
            "color":          color,
            "descripcion":    descripcion,
            "factores":       factores,
            "cobertura_pts":  max_score,
            "puntos_obtenidos": score,
            "timestamp":      datetime.now().isoformat(),
        }

    # ── SNAPSHOT AGROPECUARIO COMPLETO ────────────────────────

    def snapshot_agro(
        self,
        lat: float = -33.0,
        lon: float = -63.0,
        zona: str = "cordoba_sur",
        manuales: Optional[dict] = None,
    ) -> dict:
        """
        Ejecuta todas las consultas agropecuarias en una sola llamada.
        Retorna un snapshot unificado listo para el motor de decisión.

        `manuales`: valores cargados por el usuario (ver CLAVES_MANUALES).
        Si un valor manual está presente, reemplaza al de la API y se marca
        con origen "manual"; si no hay API ni manual, queda en None / "sin dato".
        """
        manuales = limpiar_manuales(manuales)
        zona_label = ZONAS_AGRO.get(zona, {}).get("label", zona)
        log.info(f"Iniciando snapshot agro — {zona_label}")

        cbot = self.precios_cbot_chicago()

        # Precios Rosario: manual > MATBA-ROFEX > sin dato
        precios = dict(self.precios_futuros_matba())
        origen_por_grano = {}
        for grano in ("soja", "maiz", "trigo"):
            clave = f"{grano}_rosario_usd_tn"
            if clave in manuales:
                precios[clave] = manuales[clave]
                origen_por_grano[grano] = ORIGEN_MANUAL
            elif precios.get(clave):
                origen_por_grano[grano] = ORIGEN_VIVO
            else:
                origen_por_grano[grano] = ORIGEN_SIN_DATO
        precios["origen_por_grano"] = origen_por_grano

        # Clima: la lluvia 7d manual reemplaza a la de Open-Meteo
        clima = dict(self.clima_agro(lat, lon, zona_label))
        if "lluvia_acumulada_7d_mm" in manuales:
            clima["lluvia_acumulada_7d_mm"] = manuales["lluvia_acumulada_7d_mm"]
            clima["origen_lluvia"] = ORIGEN_MANUAL

        # Logística: el gasoil manual reemplaza al de SEPA
        logistica = dict(self.costos_logisticos())
        if "gasoil_ars_litro" in manuales:
            logistica["gasoil_ars_litro"] = manuales["gasoil_ars_litro"]
            logistica["origen_gasoil"] = ORIGEN_MANUAL
        # Flete vigente a puerto (ARS/tn): solo se evalúa si lo carga el usuario;
        # la tabla de fletes de referencia está desactualizada y no puntúa.
        if "flete_ars_tn" in manuales:
            logistica["flete_ars_tn"] = manuales["flete_ars_tn"]
            logistica["origen_flete"] = ORIGEN_MANUAL

        tipo_cambio = self.tipo_cambio_y_retenciones(
            tc_manual=manuales.get("usd_oficial_ars"),
            cbot=cbot,
            retenciones_manual={k: v for k, v in manuales.items() if k.startswith("ret_")},
        )

        return {
            "timestamp":              datetime.now().isoformat(),
            "zona":                   zona_label,
            "clima":                  clima,
            "precios":                precios,
            "precios_chicago":        cbot,
            "brecha_chicago_rosario": self.brecha_chicago_rosario(
                                          cbot, precios, tipo_cambio.get("retenciones")),
            "tipo_cambio":            tipo_cambio,
            "logistica":              logistica,
            "cultivos":               self.condicion_cultivos_bcr(),
        }

    # ── Cache ─────────────────────────────────────────────────

    def _to_cache(self, clave: str, datos: dict):
        self._cache[clave] = {"datos": datos, "ts": datetime.now()}

    def _from_cache(self, clave: str) -> Optional[dict]:
        entry = self._cache.get(clave)
        if not entry:
            return None
        if datetime.now() - entry["ts"] > timedelta(minutes=self._cache_minutos):
            return None
        return entry["datos"]

    # ── Fallbacks ─────────────────────────────────────────────

    def _sin_precios_rosario(self, motivo: str = "no disponible") -> dict:
        """Respuesta cuando MATBA-ROFEX no responde: sin precios inventados."""
        return {
            "fuente": f"MATBA-ROFEX: {motivo}",
            "origen": ORIGEN_SIN_DATO,
            "timestamp": datetime.now().isoformat(),
        }

    def _sin_clima_agro(self, zona: str) -> dict:
        """Respuesta cuando Open-Meteo no responde: sin clima inventado."""
        return {
            "zona":                   zona,
            "lluvia_acumulada_7d_mm": None,
            "origen_lluvia":          ORIGEN_SIN_DATO,
            "dias_con_lluvia_7d":     None,
            "dias_helada_7d":         None,
            "ventana_cosecha_ok":     None,
            "alerta_helada":          False,
            "alerta_sequia":          False,
            "fuente":                 "Open-Meteo no disponible",
        }


# ── Demo ──────────────────────────────────────────────────────
if __name__ == "__main__":
    import urllib3
    urllib3.disable_warnings()

    print("\n  ARGO Agro — Motor de Decisión\n")
    agro = ConectorAgro()

    print("  Consultando snapshot agro (Córdoba Sur)...")
    snap = agro.snapshot_agro(lat=-33.5, lon=-63.5, zona="cordoba_sur")

    print(f"\n  Clima:")
    c = snap["clima"]
    print(f"    Temperatura:       {c.get('temperatura_c')}°C")
    print(f"    Lluvia 7 días:     {c.get('lluvia_acumulada_7d_mm')} mm")
    print(f"    Días con helada:   {c.get('dias_helada_7d')}")
    print(f"    Ventana cosecha:   {'✓ OK' if c.get('ventana_cosecha_ok') else '✗ Cerrada'}")

    print(f"\n  Precios (Rosario):")
    p = snap["precios"]
    print(f"    Soja:   USD {p.get('soja_rosario_usd_tn', 'N/D')}/tn")
    print(f"    Maíz:   USD {p.get('maiz_rosario_usd_tn', 'N/D')}/tn")
    print(f"    Trigo:  USD {p.get('trigo_rosario_usd_tn', 'N/D')}/tn")

    print(f"\n  Tipo de cambio:")
    t = snap["tipo_cambio"]
    print(f"    USD oficial:       ${t.get('usd_oficial_ars')} ARS")
    print(f"    Soja neta ARS/tn:  ${t.get('soja_precio_neto_ars_tn', 'N/D'):,.0f}")

    print(f"\n  Score de decisión — SOJA:")
    decision = agro.score_decision_venta(snap, grano="soja", zona="cordoba_sur")
    print(f"    Score:            {decision['score']}/100")
    print(f"    Recomendación:    {decision['recomendacion']}")
    print(f"    Descripción:      {decision['descripcion']}")
    print(f"\n  Factores evaluados:")
    for f in decision["factores"]:
        print(f"    {f['factor']:<30} {f['puntos']:<8} {f['estado']}")
