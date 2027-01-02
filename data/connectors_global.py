"""
ARGO — Conector de Contexto Global Agropecuario
================================================
Fuentes 100% gratuitas, sin API key:

  - FAOSTAT API     → producción, exportaciones y superficie por país
  - USDA PSD API    → oferta y demanda mundial (WASDE equivalente)
  - World Bank API  → indicadores agrícolas por país
  - Yahoo Finance   → precios CBOT de referencia global

Panel de contexto global: no depende de ninguna empresa.
Muestra el top 10 mundial de productores y el posicionamiento
de Argentina en el mercado global de granos.

Uso básico:
    from data.connectors_global import ConectorGlobal
    g = ConectorGlobal()
    ctx = g.contexto_global()
    ranking = g.ranking_productores("soja")
    señales = g.señales_mercado_mundial()
"""

import logging
import os
from datetime import datetime, timedelta
from typing import Optional

import requests
import urllib3
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

from data import mercado_programado
from data.unidades import FACTOR_CENTAVOS_BU_A_USD_TN, es_plausible

log = logging.getLogger("argo.global")

TIMEOUT = 12
HEADERS = {"User-Agent": "ARGO-GlobalConnector/1.0"}

# ── Códigos FAO por cultivo ───────────────────────────────────
FAO_CULTIVOS = {
    "soja":   "236",   # Soybeans
    "maiz":   "56",    # Maize
    "trigo":  "15",    # Wheat
    "arroz":  "27",    # Rice paddy
    "girasol":"267",   # Sunflower seed
}

# ── Códigos ISO3 países clave ─────────────────────────────────
PAISES_CLAVE = {
    "ARG": "Argentina",
    "BRA": "Brasil",
    "USA": "Estados Unidos",
    "CHN": "China",
    "IND": "India",
    "RUS": "Rusia",
    "CAN": "Canadá",
    "AUS": "Australia",
    "UKR": "Ucrania",
    "FRA": "Francia",
    "DEU": "Alemania",
    "PAR": "Paraguay",
    "URY": "Uruguay",
}

# ── Códigos World Bank indicadores agrícolas ──────────────────
WB_INDICADORES = {
    "AG.LND.AGRI.ZS":  "tierra_agricola_pct",      # % tierra agrícola
    "AG.YLD.CREL.KG":  "rendimiento_cereales_kg_ha", # Rendimiento cereales kg/ha
    "AG.PRD.FOOD.XD":  "indice_produccion_alimentos", # Índice producción alimentos
    "TX.VAL.AGRI.ZS.UN": "exportaciones_agro_pct",  # % exportaciones agro
}


def _precio_y_cierre_previo(cuerpo: dict) -> tuple:
    """
    Precio y cierre de la rueda anterior desde una serie diaria de 12 meses.
    `chartPreviousClose` no sirve acá: es el cierre previo al rango (hace un año).
    """
    r = cuerpo["chart"]["result"][0]
    meta = r["meta"]
    huso = meta.get("gmtoffset", 0)
    dia = (meta["regularMarketTime"] + huso) // 86400
    previos = [c for t, c in zip(r["timestamp"], r["indicators"]["quote"][0]["close"])
               if c and (t + huso) // 86400 < dia]
    return meta["regularMarketPrice"], previos[-1] if previos else None


class ConectorGlobal:
    """
    Conector de contexto global agropecuario.
    Provee el marco mundial para interpretar datos locales de Argentina.
    """

    def __init__(self, cache_minutos: int = 60):
        self._cache: dict = {}
        self._cache_minutos = cache_minutos

    # ── TOP 10 PRODUCTORES — FAOSTAT ─────────────────────────

    def ranking_productores(self, cultivo: str = "soja", año: Optional[int] = None) -> list[dict]:
        """
        Top 10 países productores de un cultivo según FAO.
        cultivo: "soja" | "maiz" | "trigo" | "arroz" | "girasol"

        Si `año` es None se busca el último año con datos publicados en FAOSTAT
        (probando desde el año anterior hacia atrás) y cada fila lleva `año`
        con el año realmente usado. Si la API no responde se devuelve una
        tabla de referencia estática con `referencia=True` y `año=None`: el
        panel debe rotularla como referencia, no como un año de FAO.
        """
        años_a_probar = [año] if año else [
            datetime.now().year - delta for delta in range(1, 5)
        ]
        codigo = FAO_CULTIVOS.get(cultivo, "236")

        for año_probe in años_a_probar:
            clave = f"fao_ranking_{cultivo}_{año_probe}"
            if cached := self._from_cache(clave):
                return cached
            try:
                top10 = self._consultar_fao(codigo, año_probe, cultivo)
            except Exception as e:
                # Error de red/API: no tiene sentido probar otros años
                log.warning(f"FAO ranking no disponible ({e}) — usando fallback")
                return self._fallback_ranking(cultivo)
            if top10:
                self._to_cache(clave, top10)
                log.info(f"FAO ranking OK — {cultivo} {año_probe}: {len(top10)} países")
                return top10
            log.info(f"FAO sin datos de {cultivo} para {año_probe} — probando año anterior")

        log.warning("FAO sin datos en los años probados — usando fallback")
        return self._fallback_ranking(cultivo)

    def _consultar_fao(self, codigo: str, año: int, cultivo: str) -> list[dict]:
        """Consulta FAOSTAT para un año. Lista vacía si no hay datos; lanza si falla la API."""
        url = (
            "https://faostat.fao.org/api/v1/en/data/QCL"
            f"?item={codigo}"
            f"&year={año}"
            "&element=5510"
            "&area_group=countries"
            "&output_type=objects"
        )
        resp = requests.get(url, timeout=TIMEOUT, headers=HEADERS)
        resp.raise_for_status()
        raw = resp.json().get("data", [])

        datos = []
        for item in raw:
            try:
                pais  = item.get("Area", "")
                valor = float(item.get("Value", 0))
                if valor > 0:
                    datos.append({
                        "pais":           pais,
                        "produccion_tn":  valor,
                        "produccion_mm":  round(valor / 1_000_000, 2),
                    })
            except (ValueError, TypeError):
                continue

        datos.sort(key=lambda x: x["produccion_tn"], reverse=True)
        top10 = datos[:10]

        total = sum(d["produccion_tn"] for d in top10)
        for i, d in enumerate(top10):
            d["posicion"]   = i + 1
            d["pct_global"] = round((d["produccion_tn"] / total) * 100, 1) if total else 0
            d["es_argentina"] = "Argentina" in d["pais"]
            d["año"]        = año
            d["referencia"] = False
        return top10

    @staticmethod
    def etiqueta_campaña(market_year: int) -> str:
        """
        Rótulo de campaña a partir del marketYear de USDA PSD.
        El marketYear es el año en que inicia la campaña: 2025 → "2025/26".
        """
        return f"{market_year}/{(market_year + 1) % 100:02d}"

    # ── OFERTA Y DEMANDA MUNDIAL — USDA PSD ──────────────────

    def oferta_demanda_usda(self, cultivo: str = "soja") -> dict:
        """
        Oferta y demanda MUNDIAL del USDA (PSD, FAS Open Data Services).

        Usa el endpoint de totales mundiales
        `/api/psd/commodity/{code}/world/year/{marketYear}` de
        https://apps.fas.usda.gov/OpenData, que exige una API key gratuita de
        api.data.gov en la variable de entorno USDA_API_KEY (header `API_KEY`).
        Sin clave o con error → valores de referencia rotulados como tales.

        La documentación oficial no define los nombres de campos de la
        respuesta, por eso el parseo es tolerante a camelCase/PascalCase.
        """
        clave = f"usda_psd_{cultivo}"
        if cached := self._from_cache(clave):
            return cached

        api_key = os.environ.get("USDA_API_KEY")
        if not api_key:
            log.info("USDA PSD sin USDA_API_KEY — usando referencia")
            return self._fallback_usda(cultivo, "falta USDA_API_KEY")

        try:
            codigo = self._usda_codigo_commodity(cultivo, api_key)
            atributos_id = self._usda_atributos(api_key)

            ahora = datetime.now().year
            for market_year in (ahora + 1, ahora, ahora - 1):
                filas = self._usda_get(
                    f"/api/psd/commodity/{codigo}/world/year/{market_year}", api_key)
                valores = self._usda_valores(filas, atributos_id)
                if valores.get("produccion_global_mm_tn"):
                    break
            else:
                return self._fallback_usda(cultivo, "USDA sin datos recientes")

            resultado = {
                "cultivo":   cultivo,
                "año":       market_year,
                "campaña":   self.etiqueta_campaña(market_year),
                "fuente":    "USDA PSD (FAS Open Data Services)",
                "timestamp": datetime.now().isoformat(),
                **valores,
            }

            # Señal de mercado basada en ratio stocks/uso
            ratio = valores.get("ratio_stocks_uso_pct")
            if ratio is None:
                resultado["señal_stocks"] = "N/D"
                resultado["señal_color"]  = "#888780"
                resultado["señal_desc"]   = "Sin dato de consumo para calcular stocks/uso"
            elif ratio < 15:
                resultado["señal_stocks"] = "AJUSTADO"
                resultado["señal_color"]  = "#E24B4A"
                resultado["señal_desc"]   = "Stocks mundiales bajos — presión alcista en precios"
            elif ratio < 25:
                resultado["señal_stocks"] = "MODERADO"
                resultado["señal_color"]  = "#BA7517"
                resultado["señal_desc"]   = "Stocks en rango normal — mercado equilibrado"
            else:
                resultado["señal_stocks"] = "HOLGADO"
                resultado["señal_color"]  = "#639922"
                resultado["señal_desc"]   = "Stocks abundantes — presión bajista en precios"

            self._to_cache(clave, resultado)
            log.info(f"USDA PSD OK — {cultivo} {market_year}: stocks/uso={ratio}%")
            return resultado

        except Exception as e:
            log.warning(f"USDA PSD no disponible ({e}) — usando fallback")
            return self._fallback_usda(cultivo, "USDA no disponible")

    # ── helpers USDA PSD ──────────────────────────────────────

    USDA_BASE = "https://apps.fas.usda.gov/OpenData"
    # Códigos de respaldo si falla el listado /api/psd/commodities
    USDA_CODIGOS = {"soja": "2222000", "maiz": "0440000", "trigo": "0410000"}
    USDA_NOMBRES = {"soja": "soybean", "maiz": "corn", "trigo": "wheat"}

    def _usda_get(self, ruta: str, api_key: str):
        resp = requests.get(f"{self.USDA_BASE}{ruta}", timeout=TIMEOUT,
                            headers={**HEADERS, "API_KEY": api_key})
        resp.raise_for_status()
        datos = resp.json()
        if isinstance(datos, dict):
            for k in ("data", "results", "items"):
                if isinstance(datos.get(k), list):
                    return datos[k]
        return datos

    @staticmethod
    def _campo(fila: dict, *candidatos, contiene: Optional[str] = None):
        """Valor de un campo tolerando camelCase / PascalCase / snake_case."""
        norm = {str(k).replace("_", "").lower(): v for k, v in fila.items()}
        for c in candidatos:
            if c.replace("_", "").lower() in norm:
                return norm[c.replace("_", "").lower()]
        if contiene:
            for k, v in norm.items():
                if contiene in k:
                    return v
        return None

    def _usda_codigo_commodity(self, cultivo: str, api_key: str) -> str:
        """Busca el código del commodity por nombre; cae al código conocido."""
        try:
            nombre = self.USDA_NOMBRES[cultivo]
            for fila in self._usda_get("/api/psd/commodities", api_key):
                texto = " ".join(str(v).lower() for v in fila.values()
                                 if isinstance(v, str))
                if nombre in texto:
                    codigo = self._campo(fila, "commodityCode", contiene="code")
                    if codigo not in (None, ""):
                        return str(codigo)
        except Exception as e:
            log.info(f"USDA commodities no disponible ({e}) — código por defecto")
        return self.USDA_CODIGOS.get(cultivo, "2222000")

    def _usda_atributos(self, api_key: str) -> dict:
        """Mapa attributeId → descripción normalizada (sin espacios, minúsculas)."""
        mapa = {}
        for fila in self._usda_get("/api/psd/commodityAttributes", api_key):
            attr_id = self._campo(fila, "attributeId", contiene="attributeid")
            desc = self._campo(fila, "attributeName", "attributeDescription",
                               "description", contiene="name")
            if attr_id is not None and desc:
                mapa[str(attr_id)] = "".join(str(desc).lower().split())
        return mapa

    def _usda_valores(self, filas: list, atributos_id: dict) -> dict:
        """
        Convierte filas PSD (miles de toneladas) a MM tn y calcula stocks/uso.
        Stocks/uso = existencias finales / consumo doméstico.
        """
        nombres = {
            "production":          "produccion_global_mm_tn",
            "totalsupply":         "oferta_total_mm_tn",
            "exports":             "exportaciones_mm_tn",
            "imports":             "importaciones_mm_tn",
            "endingstocks":        "stocks_finales_mm_tn",
            "domesticconsumption": "consumo_domestico_mm_tn",
        }
        out: dict = {}
        for fila in filas or []:
            attr = self._campo(fila, "attributeId", contiene="attributeid")
            desc = atributos_id.get(str(attr)) or "".join(
                str(self._campo(fila, "attributeName", "attributeDescription") or "")
                .lower().split())
            destino = nombres.get(desc)
            valor = self._campo(fila, "value")
            if destino and valor not in (None, ""):
                out[destino] = round(float(valor) / 1000, 2)
        stocks, consumo = out.get("stocks_finales_mm_tn"), out.get("consumo_domestico_mm_tn")
        if stocks is not None and consumo:
            out["ratio_stocks_uso_pct"] = round(stocks / consumo * 100, 1)
        return out

    # ── INDICADORES WORLD BANK ────────────────────────────────

    def indicadores_world_bank(self, paises: list[str] | None = None) -> dict:
        """
        Indicadores agrícolas clave por país desde World Bank Open Data.
        Retorna datos del año más reciente disponible.
        """
        clave = "world_bank_agro"
        if cached := self._from_cache(clave):
            return cached

        if paises is None:
            paises = ["ARG", "BRA", "USA", "CHN", "IND"]

        resultado: dict = {"timestamp": datetime.now().isoformat(), "paises": {}}

        for iso3 in paises:
            nombre = PAISES_CLAVE.get(iso3, iso3)
            resultado["paises"][iso3] = {"nombre": nombre}

            for indicador, campo in WB_INDICADORES.items():
                try:
                    url = (
                        f"https://api.worldbank.org/v2/country/{iso3}"
                        f"/indicator/{indicador}"
                        "?format=json&mrv=1&per_page=1"
                    )
                    resp = requests.get(url, timeout=TIMEOUT, headers=HEADERS)
                    resp.raise_for_status()
                    data = resp.json()
                    if len(data) > 1 and data[1]:
                        valor = data[1][0].get("value")
                        año   = data[1][0].get("date")
                        if valor is not None:
                            resultado["paises"][iso3][campo] = round(float(valor), 2)
                            resultado["paises"][iso3]["año_dato"] = año
                except Exception:
                    pass

        resultado["fuente"] = "World Bank Open Data"
        self._to_cache(clave, resultado)
        return resultado

    # ── PRECIOS GLOBALES CBOT ─────────────────────────────────

    def precios_globales_cbot(self) -> dict:
        """
        Precios de referencia global CBOT con fuentes en cascada.
        """
        clave = "cbot_global"
        if cached := self._from_cache(clave):
            return cached

        simbolos = {
            # CBOT cotiza en centavos/bushel → factor a USD/tn (ver data/unidades.py)
            "ZS=F": ("soja",  FACTOR_CENTAVOS_BU_A_USD_TN["soja"],  "USD/tn"),
            "ZC=F": ("maiz",  FACTOR_CENTAVOS_BU_A_USD_TN["maiz"],  "USD/tn"),
            "ZW=F": ("trigo", FACTOR_CENTAVOS_BU_A_USD_TN["trigo"], "USD/tn"),
            "CL=F": ("wti",   1.0,    "USD/barril"),
            "BZ=F": ("brent", 1.0,    "USD/barril"),
        }

        datos: dict = {"timestamp": datetime.now().isoformat()}

        for simbolo, (nombre, factor, unidad) in simbolos.items():
            precio, prev = self._fetch_cbot_con_variacion(simbolo, factor)
            if precio is not None and nombre in FACTOR_CENTAVOS_BU_A_USD_TN \
                    and not es_plausible(nombre, precio):
                precio = None  # error de unidad: mejor sin dato
            if precio is not None:
                cambio = round(precio - prev, 2) if prev else 0
                cambio_pct = round((cambio / prev) * 100, 2) if prev else 0
                sin_variacion = not prev
                datos[nombre] = {
                    "precio":     round(precio, 2),
                    "cambio":     cambio,
                    "cambio_pct": cambio_pct,
                    "sin_variacion": sin_variacion,
                    "unidad":     unidad,
                    "tendencia":  "↑" if cambio > 0 else "↓" if cambio < 0 else "→",
                    "color":      "#639922" if cambio > 0 else "#E24B4A" if cambio < 0 else "#BA7517",
                }
                log.info(f"CBOT {nombre}: {round(precio,2)} {unidad} ({cambio_pct:+.1f}%)")

        datos["fuente"] = "Yahoo Finance / stooq / CBOT Chicago"
        if len(datos) > 2:          # no cachear una falla total
            self._to_cache(clave, datos)
        return datos

    def _fetch_cbot_con_variacion(self, simbolo: str, factor: float):
        """Intenta obtener precio actual y precio anterior para calcular variación."""
        # Primero la recolección programada: Yahoo responde 429 a la IP de Render
        try:
            precio, prev = _precio_y_cierre_previo(
                mercado_programado.respuesta_guardada(simbolo))
            return precio * factor, prev * factor if prev else None
        except (KeyError, IndexError, TypeError):
            pass  # símbolo no recolectado o archivo viejo: consulta directa

        # Fuente 1: Yahoo Finance v8
        for host in ["query1", "query2"]:
            try:
                url = f"https://{host}.finance.yahoo.com/v8/finance/chart/{simbolo}?interval=1d&range=1d"
                headers = {
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
                    "Accept": "application/json",
                    "Referer": "https://finance.yahoo.com",
                }
                resp = requests.get(url, timeout=TIMEOUT, headers=headers)
                if resp.status_code == 200:
                    meta = resp.json()["chart"]["result"][0]["meta"]
                    precio = meta["regularMarketPrice"] * factor
                    prev   = meta.get("chartPreviousClose", meta["regularMarketPrice"]) * factor
                    return precio, prev
            except Exception:
                pass

        # Fuente 2: stooq.com
        try:
            stooq_simbolo = simbolo.lower().replace("=", "")
            url = f"https://stooq.com/q/l/?s={stooq_simbolo}&f=sd2t2ohlcv&h&e=csv"
            resp = requests.get(url, timeout=TIMEOUT,
                                headers={"User-Agent": "Mozilla/5.0 (compatible; ARGO/1.0)"})
            if resp.status_code == 200:
                lines = resp.text.strip().split("\n")
                if len(lines) > 1:
                    cols = lines[1].split(",")
                    if len(cols) > 4 and cols[4] not in ("N/D", ""):
                        precio = float(cols[4]) * factor
                        return precio, None   # stooq no da el cierre anterior
        except Exception:
            pass

        return None, None

    # ── SEÑALES DE MERCADO MUNDIAL ────────────────────────────

    def señales_mercado_mundial(self) -> list[dict]:
        """
        Cruza datos globales y genera señales interpretadas para el usuario.
        Retorna lista de señales ordenadas por impacto en Argentina.
        """
        señales = []

        try:
            precios = self.precios_globales_cbot()
            usda_soja = self.oferta_demanda_usda("soja")
            usda_maiz = self.oferta_demanda_usda("maiz")

            # Señal 1: Tendencia de precio soja Chicago
            soja = precios.get("soja", {})
            if soja:
                cpct = soja.get("cambio_pct", 0)
                if abs(cpct) >= 1.5:
                    señales.append({
                        "titulo": f"Soja Chicago {soja['tendencia']} {abs(cpct):.1f}%",
                        "descripcion": (
                            f"Precio de referencia global en USD {soja['precio']}/tn. "
                            f"{'Movimiento alcista favorece exportaciones argentinas.'  if cpct > 0 else 'Caída impacta precio en Rosario.'}"
                        ),
                        "impacto":    "ALTO",
                        "color":      soja["color"],
                        "categoria":  "Precio",
                    })

            # Señal 2: Estado de stocks mundiales de soja
            señal_stock = usda_soja.get("señal_stocks")
            if señal_stock:
                señales.append({
                    "titulo":      f"Stocks mundiales soja: {señal_stock}",
                    "descripcion": usda_soja.get("señal_desc", ""),
                    "impacto":     "ALTO" if señal_stock == "AJUSTADO" else "MEDIO",
                    "color":       usda_soja.get("señal_color", "#BA7517"),
                    "categoria":   "Oferta global",
                })

            # Señal 3: Tendencia trigo (competidor en mercado mundial)
            trigo = precios.get("trigo", {})
            if trigo and abs(trigo.get("cambio_pct", 0)) >= 1.0:
                cpct = trigo.get("cambio_pct", 0)
                señales.append({
                    "titulo": f"Trigo Chicago {trigo['tendencia']} {abs(cpct):.1f}%",
                    "descripcion": (
                        f"Precio referencia USD {trigo['precio']}/tn. "
                        "Trigo competidor directo de Argentina en mercados de exportación."
                    ),
                    "impacto":   "MEDIO",
                    "color":     trigo["color"],
                    "categoria": "Precio",
                })

            # Señal 4: Petróleo (impacto en costos logísticos)
            wti = precios.get("wti", {})
            if wti and abs(wti.get("cambio_pct", 0)) >= 2.0:
                cpct = wti.get("cambio_pct", 0)
                señales.append({
                    "titulo": f"Petróleo WTI {wti['tendencia']} {abs(cpct):.1f}%",
                    "descripcion": (
                        f"USD {wti['precio']}/barril. "
                        f"{'Sube el costo del gasoil y fletes.' if cpct > 0 else 'Baja presión sobre costos logísticos.'}"
                    ),
                    "impacto":   "MEDIO",
                    "color":     "#D85A30" if cpct > 0 else "#639922",
                    "categoria": "Logística",
                })

            # Señal 5: Posición de Argentina en ranking soja
            ranking_soja = self.ranking_productores("soja")
            pos_arg = next((r for r in ranking_soja if r.get("es_argentina")), None)
            if pos_arg:
                señales.append({
                    "titulo": f"Argentina #{pos_arg['posicion']} productor mundial de soja",
                    "descripcion": (
                        f"{pos_arg['produccion_mm']} MM tn — {pos_arg['pct_global']}% de la producción global. "
                        "Cualquier variación en clima o política cambiaria impacta directamente el precio mundial."
                        + (" (Cifra de referencia fija: FAOSTAT no disponible.)"
                           if pos_arg.get("referencia") else "")
                    ),
                    "impacto":   "MEDIO",
                    "color":     "#378ADD",
                    "categoria": "Posición global",
                })

            # Señal 6: Maíz — comparar tendencia vs soja
            maiz = precios.get("maiz", {})
            soja_precio = soja.get("precio", 0)
            maiz_precio = maiz.get("precio", 0)
            if soja_precio and maiz_precio:
                ratio_sm = round(soja_precio / maiz_precio, 2)
                if ratio_sm > 2.5:
                    señales.append({
                        "titulo": f"Relación soja/maíz: {ratio_sm}x — favorable a soja",
                        "descripcion": (
                            f"Ratio precio soja/maíz en {ratio_sm}x. "
                            "Por encima de 2.3x conviene priorizar soja en la rotación de cultivos."
                        ),
                        "impacto":   "MEDIO",
                        "color":     "#639922",
                        "categoria": "Estrategia cultivo",
                    })
                elif ratio_sm < 2.0:
                    señales.append({
                        "titulo": f"Relación soja/maíz: {ratio_sm}x — favorable a maíz",
                        "descripcion": (
                            f"Ratio precio soja/maíz en {ratio_sm}x. "
                            "Por debajo de 2.0x el maíz ofrece mejor retorno relativo por hectárea."
                        ),
                        "impacto":   "MEDIO",
                        "color":     "#BA7517",
                        "categoria": "Estrategia cultivo",
                    })

            # Señal 7: Brent vs WTI (spread logístico)
            brent = precios.get("brent", {})
            if wti and brent:
                spread = round(brent.get("precio", 0) - wti.get("precio", 0), 2)
                if spread > 5:
                    señales.append({
                        "titulo": f"Spread Brent-WTI: USD {spread}/barril",
                        "descripcion": (
                            "Spread elevado indica tensión en mercados de crudo internacional. "
                            "Impacto potencial en costos de exportación marítima."
                        ),
                        "impacto":   "BAJO",
                        "color":     "#BA7517",
                        "categoria": "Logística",
                    })

        except Exception as e:
            log.warning(f"Error generando señales globales: {e}")

        return señales

    # ── SNAPSHOT GLOBAL COMPLETO ──────────────────────────────

    def contexto_global(self, cultivo: str = "soja") -> dict:
        """
        Snapshot completo de contexto global.
        Combina ranking FAO, USDA, World Bank y CBOT.
        """
        log.info("Iniciando contexto global agropecuario...")
        return {
            "timestamp":      datetime.now().isoformat(),
            "cultivo":        cultivo,
            "ranking_fao":    self.ranking_productores(cultivo),
            "usda":           self.oferta_demanda_usda(cultivo),
            "precios_cbot":   self.precios_globales_cbot(),
            "world_bank":     self.indicadores_world_bank(),
            "señales":        self.señales_mercado_mundial(),
        }

    # ── Cache ─────────────────────────────────────────────────

    def _to_cache(self, clave: str, datos):
        self._cache[clave] = {"datos": datos, "ts": datetime.now()}

    def _from_cache(self, clave: str):
        entry = self._cache.get(clave)
        if not entry:
            return None
        if datetime.now() - entry["ts"] > timedelta(minutes=self._cache_minutos):
            return None
        return entry["datos"]

    # ── Fallbacks ─────────────────────────────────────────────

    def _fallback_ranking(self, cultivo: str) -> list[dict]:
        rankings = {
            "soja": [
                {"posicion": 1, "pais": "Brasil",          "produccion_mm": 155.0, "pct_global": 34.9, "es_argentina": False},
                {"posicion": 2, "pais": "Estados Unidos",  "produccion_mm": 116.0, "pct_global": 26.1, "es_argentina": False},
                {"posicion": 3, "pais": "Argentina",       "produccion_mm":  50.0, "pct_global": 11.3, "es_argentina": True},
                {"posicion": 4, "pais": "China",           "produccion_mm":  20.3, "pct_global":  4.6, "es_argentina": False},
                {"posicion": 5, "pais": "India",           "produccion_mm":  13.0, "pct_global":  2.9, "es_argentina": False},
                {"posicion": 6, "pais": "Paraguay",        "produccion_mm":  9.8,  "pct_global":  2.2, "es_argentina": False},
                {"posicion": 7, "pais": "Canadá",          "produccion_mm":  6.4,  "pct_global":  1.4, "es_argentina": False},
                {"posicion": 8, "pais": "Uruguay",         "produccion_mm":  2.8,  "pct_global":  0.6, "es_argentina": False},
                {"posicion": 9, "pais": "Bolivia",         "produccion_mm":  2.5,  "pct_global":  0.6, "es_argentina": False},
                {"posicion":10, "pais": "Rusia",           "produccion_mm":  2.1,  "pct_global":  0.5, "es_argentina": False},
            ],
            "maiz": [
                {"posicion": 1, "pais": "Estados Unidos",  "produccion_mm": 390.0, "pct_global": 32.0, "es_argentina": False},
                {"posicion": 2, "pais": "China",           "produccion_mm": 277.0, "pct_global": 22.7, "es_argentina": False},
                {"posicion": 3, "pais": "Brasil",          "produccion_mm": 137.0, "pct_global": 11.2, "es_argentina": False},
                {"posicion": 4, "pais": "Argentina",       "produccion_mm":  55.0, "pct_global":  4.5, "es_argentina": True},
                {"posicion": 5, "pais": "Ucrania",         "produccion_mm":  27.0, "pct_global":  2.2, "es_argentina": False},
                {"posicion": 6, "pais": "India",           "produccion_mm":  23.0, "pct_global":  1.9, "es_argentina": False},
                {"posicion": 7, "pais": "México",          "produccion_mm":  22.0, "pct_global":  1.8, "es_argentina": False},
                {"posicion": 8, "pais": "Sudáfrica",       "produccion_mm":  16.0, "pct_global":  1.3, "es_argentina": False},
                {"posicion": 9, "pais": "Rumania",         "produccion_mm":  13.0, "pct_global":  1.1, "es_argentina": False},
                {"posicion":10, "pais": "Indonesia",       "produccion_mm":  11.0, "pct_global":  0.9, "es_argentina": False},
            ],
            "trigo": [
                {"posicion": 1, "pais": "China",           "produccion_mm": 138.0, "pct_global": 17.9, "es_argentina": False},
                {"posicion": 2, "pais": "India",           "produccion_mm": 108.0, "pct_global": 14.0, "es_argentina": False},
                {"posicion": 3, "pais": "Rusia",           "produccion_mm":  92.0, "pct_global": 11.9, "es_argentina": False},
                {"posicion": 4, "pais": "Estados Unidos",  "produccion_mm":  45.0, "pct_global":  5.8, "es_argentina": False},
                {"posicion": 5, "pais": "Canadá",          "produccion_mm":  35.0, "pct_global":  4.5, "es_argentina": False},
                {"posicion": 6, "pais": "Francia",         "produccion_mm":  32.0, "pct_global":  4.1, "es_argentina": False},
                {"posicion": 7, "pais": "Ucrania",         "produccion_mm":  24.0, "pct_global":  3.1, "es_argentina": False},
                {"posicion": 8, "pais": "Pakistán",        "produccion_mm":  26.0, "pct_global":  3.4, "es_argentina": False},
                {"posicion": 9, "pais": "Australia",       "produccion_mm":  25.0, "pct_global":  3.2, "es_argentina": False},
                {"posicion":10, "pais": "Argentina",       "produccion_mm":  22.0, "pct_global":  2.9, "es_argentina": True},
            ],
            "girasol": [
                {"posicion": 1, "pais": "Ucrania",         "produccion_mm":  11.2, "pct_global": 29.0, "es_argentina": False},
                {"posicion": 2, "pais": "Rusia",           "produccion_mm":  15.1, "pct_global": 39.0, "es_argentina": False},
                {"posicion": 3, "pais": "Argentina",       "produccion_mm":   3.8, "pct_global":  9.8, "es_argentina": True},
                {"posicion": 4, "pais": "China",           "produccion_mm":   2.9, "pct_global":  7.5, "es_argentina": False},
                {"posicion": 5, "pais": "Rumania",         "produccion_mm":   2.1, "pct_global":  5.4, "es_argentina": False},
                {"posicion": 6, "pais": "Bulgaria",        "produccion_mm":   1.4, "pct_global":  3.6, "es_argentina": False},
                {"posicion": 7, "pais": "Hungría",         "produccion_mm":   1.2, "pct_global":  3.1, "es_argentina": False},
                {"posicion": 8, "pais": "Francia",         "produccion_mm":   0.9, "pct_global":  2.3, "es_argentina": False},
                {"posicion": 9, "pais": "Turquía",         "produccion_mm":   0.7, "pct_global":  1.8, "es_argentina": False},
                {"posicion":10, "pais": "Serbia",          "produccion_mm":   0.5, "pct_global":  1.3, "es_argentina": False},
            ],
        }
        tabla = rankings.get(cultivo, rankings["soja"])
        # Tabla estática: no se le atribuye un año de FAO
        return [dict(fila, **{"año": None, "referencia": True}) for fila in tabla]

    def _fallback_usda(self, cultivo: str, motivo: str = "no disponible") -> dict:
        """Sin datos USDA: no se inventan cifras; el panel muestra N/D."""
        return {
            "cultivo":      cultivo,
            "año":          None,
            "campaña":      None,
            "referencia":   True,
            "señal_stocks": None,
            "señal_color":  "#888780",
            "señal_desc":   "Sin datos del USDA",
            "fuente":       f"referencia — {motivo}",
            "timestamp":    datetime.now().isoformat(),
        }


# ── Demo ──────────────────────────────────────────────────────
if __name__ == "__main__":
    print("\n  ARGO — Contexto Global Agropecuario\n")
    g = ConectorGlobal()

    print("  Top 5 productores mundiales de soja (FAO)...")
    ranking = g.ranking_productores("soja")
    for r in ranking[:5]:
        flag = "◀ ARGENTINA" if r["es_argentina"] else ""
        print(f"    #{r['posicion']} {r['pais']:<20} {r['produccion_mm']:>6.1f} MM tn  "
              f"({r['pct_global']}% global) {flag}")

    print("\n  Precios CBOT Chicago...")
    precios = g.precios_globales_cbot()
    for grano in ("soja", "maiz", "trigo"):
        p = precios.get(grano, {})
        if p:
            print(f"    {grano:<8} USD {p['precio']:>7.2f}/tn  "
                  f"{p['tendencia']} {p['cambio_pct']:+.1f}%")

    print("\n  USDA — Oferta y demanda mundial soja...")
    usda = g.oferta_demanda_usda("soja")
    print(f"    Producción global:  {usda.get('produccion_global_mm_tn', 'N/D')} MM tn")
    print(f"    Stocks finales:     {usda.get('stocks_finales_mm_tn', 'N/D')} MM tn")
    print(f"    Ratio stocks/uso:   {usda.get('ratio_stocks_uso_pct', 'N/D')}%")
    print(f"    Señal:              {usda.get('señal_stocks')} — {usda.get('señal_desc')}")

    print("\n  Señales de mercado mundial...")
    señales = g.señales_mercado_mundial()
    for s in señales:
        print(f"    [{s['impacto']:<5}] {s['titulo']}")
        print(f"           {s['descripcion']}")
