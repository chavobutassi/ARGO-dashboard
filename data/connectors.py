"""
ARGO — Conector de Datos Públicos
===================================
Fuentes 100% gratuitas, sin API key:

  - Open-Meteo    → clima en tiempo real (cualquier coordenada)
  - Yahoo Finance → precios de commodities (soja, maíz, petróleo)
  - BCRA API      → tipo de cambio oficial Argentina
  - SEPA / MINEM  → precios de combustibles Argentina

Uso básico:
    from data.connectors import ConectorDatos
    datos = ConectorDatos()
    clima    = datos.clima_actual(lat=-34.6, lon=-58.4)
    precios  = datos.precios_commodities()
    cambio   = datos.tipo_cambio_bcra()
    lecturas = datos.snapshot_a_lecturas(datos.snapshot_completo())
"""

import logging
from datetime import datetime, timedelta
from typing import Optional

import requests
import urllib3
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

from data.clima_programado import respuesta_guardada
from data.unidades import FACTOR_CENTAVOS_BU_A_USD_TN, es_plausible

log = logging.getLogger("argo.data")

TIMEOUT = 10
HEADERS = {"User-Agent": "ARGO-DataConnector/1.0"}
DIAS_ACUMULADO = 30          # ventana de la lluvia acumulada
MAX_ANTIGUEDAD_GASOIL = 62   # días; un dato más viejo no se muestra como actual


def consultar_gasoil() -> tuple[float, str]:
    """(precio ARS/l, período). Lanza excepción si no hay un dato reciente."""
    url = ("https://datos.gob.ar/api/3/action/datastore_search"
           "?resource_id=80ac25de-a44a-4445-9215-0bbc5c6e9b40"
           "&limit=1&sort=indice_tiempo desc")
    resp = requests.get(url, timeout=TIMEOUT, headers=HEADERS)
    resp.raise_for_status()
    fila = resp.json()["result"]["records"][0]
    periodo = str(fila["indice_tiempo"])
    fecha = datetime.fromisoformat((periodo + "-01")[:10])
    if (datetime.now() - fecha).days > MAX_ANTIGUEDAD_GASOIL:
        raise ValueError(f"último dato de gasoil demasiado viejo: {periodo}")
    precio = float(fila["gasoil_grado_2"])
    if precio <= 0:
        raise ValueError("precio de gasoil no válido")
    return precio, periodo


class ConectorDatos:
    """
    Conector unificado a fuentes de datos públicas.
    Cachea resultados por N minutos para no saturar las APIs.
    """

    def __init__(self, cache_minutos: int = 30):
        self._cache: dict = {}
        self._cache_minutos = cache_minutos

    # ── CLIMA — Open-Meteo (gratis, sin key) ──────────────────

    def clima_actual(
        self,
        lat: float = -34.6037,
        lon: float = -58.3816,
        nombre_lugar: str = "Buenos Aires",
    ) -> dict:
        """
        Devuelve condiciones climáticas actuales para cualquier coordenada.
        Default: Buenos Aires.
        """
        clave = f"clima_{lat}_{lon}"
        if cached := self._from_cache(clave):
            return cached

        url = (
            "https://api.open-meteo.com/v1/forecast"
            f"?latitude={lat}&longitude={lon}"
            "&current=temperature_2m,precipitation,wind_speed_10m,"
            "weather_code,relative_humidity_2m"
            "&daily=precipitation_sum,temperature_2m_min"
            f"&past_days={DIAS_ACUMULADO}&forecast_days=7"
            "&timezone=auto"
        )
        try:
            cuerpo = respuesta_guardada(lat, lon)
            if cuerpo is None:
                resp = requests.get(url, timeout=TIMEOUT, headers=HEADERS)
                resp.raise_for_status()
                cuerpo = resp.json()
            raw = cuerpo["current"]
            diario = cuerpo.get("daily", {})
            lluvias = diario.get("precipitation_sum", [])
            minimas = diario.get("temperature_2m_min", [])

            # [0:30] son los 30 días cerrados; [30] es hoy; el resto, pronóstico
            pasados = [v for v in lluvias[:DIAS_ACUMULADO] if v is not None]
            acumulada = (round(sum(pasados), 1)
                         if len(pasados) >= DIAS_ACUMULADO - 3 else None)
            proximas = [v for v in minimas[DIAS_ACUMULADO:] if v is not None]
            lluvia_hoy = (lluvias[DIAS_ACUMULADO]
                          if len(lluvias) > DIAS_ACUMULADO else None)

            datos = {
                "lugar":            nombre_lugar,
                "lat":              lat,
                "lon":              lon,
                "timestamp":        raw["time"],
                "temperatura_c":    raw["temperature_2m"],
                "precipitacion_mm": lluvia_hoy,
                "precipitacion_acumulada_30d_mm": acumulada,
                "temperatura_minima_7d_c": min(proximas) if proximas else None,
                "viento_kmh":       raw["wind_speed_10m"],
                "humedad_pct":      raw["relative_humidity_2m"],
                "codigo_clima":     raw["weather_code"],
                "descripcion":      self._describir_clima(raw["weather_code"]),
                "fuente":           "Open-Meteo",
            }
            self._to_cache(clave, datos)
            log.info(f"Clima OK — {nombre_lugar}: {datos['temperatura_c']}°C, "
                     f"{datos['precipitacion_mm']}mm")
            return datos

        except Exception as e:
            log.warning(f"Clima no disponible ({e}) — sin dato")
            return {"lugar": nombre_lugar, "fuente": "sin dato"}

    def clima_multiple(self, ubicaciones: list[dict]) -> list[dict]:
        """
        Clima para múltiples ubicaciones.
        ubicaciones = [{"nombre": "Rosario", "lat": -32.94, "lon": -60.65}, ...]
        """
        return [
            self.clima_actual(u["lat"], u["lon"], u["nombre"])
            for u in ubicaciones
        ]

    # ── COMMODITIES — Yahoo Finance ───────────────────────────

    def precios_commodities(self) -> dict:
        """
        Precios actuales de commodities clave para Argentina.
        Fuentes en cascada: Yahoo Finance v8 → stooq → sin dato
        """
        clave = "commodities"
        if cached := self._from_cache(clave):
            return cached

        simbolos = {
            # CBOT cotiza en centavos/bushel → factor a USD/tn (ver data/unidades.py)
            "ZS=F": ("soja",           FACTOR_CENTAVOS_BU_A_USD_TN["soja"]),
            "ZC=F": ("maiz",           FACTOR_CENTAVOS_BU_A_USD_TN["maiz"]),
            "ZW=F": ("trigo",          FACTOR_CENTAVOS_BU_A_USD_TN["trigo"]),
            "CL=F": ("petroleo_wti",   1.0),
            "BZ=F": ("petroleo_brent", 1.0),
        }

        datos: dict = {"timestamp": datetime.now().isoformat()}
        errores = 0

        for simbolo, (nombre, factor) in simbolos.items():
            precio = self._fetch_precio_commodity(simbolo, factor)
            if precio is not None and nombre in FACTOR_CENTAVOS_BU_A_USD_TN \
                    and not es_plausible(nombre, precio):
                precio = None  # error de unidad: mejor sin dato que dato falso
            if precio is not None:
                datos[nombre] = precio
                log.info(f"Commodity OK — {nombre}: {precio}")
            else:
                log.warning(f"Commodity {nombre} no disponible — todas las fuentes fallaron")
                errores += 1

        if errores == len(simbolos):
            return {"timestamp": datetime.now().isoformat(), "fuente": "sin dato"}

        datos["fuente"] = "Yahoo Finance / stooq (tiempo real)"
        self._to_cache(clave, datos)
        return datos

    def _fetch_precio_commodity(self, simbolo: str, factor: float) -> float | None:
        """
        Intenta obtener el precio desde múltiples fuentes en cascada.
        """
        # Fuente 1: Yahoo Finance v8 con headers de browser
        for host in ["query1", "query2"]:
            try:
                url = f"https://{host}.finance.yahoo.com/v8/finance/chart/{simbolo}?interval=1d&range=1d"
                headers = {
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
                    "Accept": "application/json",
                    "Accept-Language": "en-US,en;q=0.9",
                    "Referer": "https://finance.yahoo.com",
                }
                resp = requests.get(url, timeout=TIMEOUT, headers=headers)
                if resp.status_code == 200:
                    precio_raw = resp.json()["chart"]["result"][0]["meta"]["regularMarketPrice"]
                    return round(precio_raw * factor, 2)
            except Exception:
                pass

        # Fuente 2: stooq.com (sin auth, gratuito)
        try:
            stooq_simbolo = simbolo.lower().replace("=", "")
            url = f"https://stooq.com/q/l/?s={stooq_simbolo}&f=sd2t2ohlcv&h&e=csv"
            headers = {"User-Agent": "Mozilla/5.0 (compatible; ARGO/1.0)"}
            resp = requests.get(url, timeout=TIMEOUT, headers=headers)
            if resp.status_code == 200:
                lines = resp.text.strip().split("\n")
                if len(lines) > 1 and lines[1]:
                    cols = lines[1].split(",")
                    if len(cols) > 4 and cols[4] != "N/D":
                        return round(float(cols[4]) * factor, 2)
        except Exception:
            pass

        return None

    # ── TIPO DE CAMBIO — BCRA API ─────────────────────────────

    def tipo_cambio_bcra(self) -> dict:
        """
        Tipo de cambio oficial del BCRA.
        Endpoint público: https://api.bcra.gob.ar/estadisticas/v3.0/
        Variable 1 = Tipo de cambio minorista ($ por USD)
        """
        clave = "tipo_cambio"
        if cached := self._from_cache(clave):
            return cached

        try:
            # dolarapi.com — gratuito, sin key, tipo de cambio oficial en tiempo real
            url = "https://dolarapi.com/v1/dolares/oficial"
            resp = requests.get(url, timeout=TIMEOUT, headers=HEADERS)
            resp.raise_for_status()
            data = resp.json()
            # Promedio entre compra y venta
            valor = round((float(data["compra"]) + float(data["venta"])) / 2, 2)

            datos = {
                "usd_oficial_ars": float(valor),
                "timestamp":        datetime.now().isoformat(),
                "fuente":           "dolarapi.com (dólar oficial)",
            }
            self._to_cache(clave, datos)
            log.info(f"Tipo de cambio OK — USD/ARS: {valor}")
            return datos

        except Exception as e:
            log.warning(f"Tipo de cambio no disponible ({e}) — sin dato")
            return {"timestamp": datetime.now().isoformat(), "fuente": "sin dato"}

    # ── COMBUSTIBLES — SEPA / MINEM ──────────────────────────

    def precio_combustibles(self) -> dict:
        """Gasoil grado 2 desde datos.gob.ar. Sin dato reciente → sin valor."""
        clave = "combustibles"
        if cached := self._from_cache(clave):
            return cached

        try:
            gasoil, periodo = consultar_gasoil()
        except Exception as e:
            log.warning(f"Combustibles no disponible ({e}) — sin dato")
            return {"timestamp": datetime.now().isoformat(), "fuente": "sin dato"}

        datos = {
            "gasoil_ars_litro": gasoil,
            "periodo":          periodo,
            "timestamp":        datetime.now().isoformat(),
            "fuente":           "datos.gob.ar",
        }
        self._to_cache(clave, datos)
        return datos

    # ── SNAPSHOT COMPLETO ─────────────────────────────────────

    def snapshot_completo(
        self,
        lat: float = -34.6037,
        lon: float = -58.3816,
        lugar: str = "Buenos Aires",
    ) -> dict:
        """
        Ejecuta todas las consultas y devuelve un snapshot unificado.
        Útil para alimentar el motor ARGO en una sola llamada.
        """
        log.info(f"Iniciando snapshot completo — {lugar}")
        # Las cuatro fuentes se consultan a la vez: la espera total es la de la
        # más lenta, no la suma de todas.
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=4) as pool:
            f_clima = pool.submit(self.clima_actual, lat, lon, lugar)
            f_comm = pool.submit(self.precios_commodities)
            f_tc = pool.submit(self.tipo_cambio_bcra)
            f_comb = pool.submit(self.precio_combustibles)
            return {
                "timestamp":   datetime.now().isoformat(),
                "lugar":       lugar,
                "clima":       f_clima.result(),
                "commodities": f_comm.result(),
                "tipo_cambio": f_tc.result(),
                "combustibles":f_comb.result(),
            }

    def snapshot_a_lecturas(self, snapshot: dict) -> list:
        """
        Convierte un snapshot en lista de LecturaIndicador para el motor ARGO.
        Solo incluye valores que no sean None.
        """
        from core.risk_scorer import LecturaIndicador

        c = snapshot.get("clima", {})
        p = snapshot.get("commodities", {})
        t = snapshot.get("tipo_cambio", {})
        f = snapshot.get("combustibles", {})

        mapeo = {
            "precipitacion_mm":          c.get("precipitacion_mm"),
            "precipitacion_acumulada_mm": c.get("precipitacion_acumulada_30d_mm"),
            "viento_kmh":                c.get("viento_kmh"),
            "temperatura_c":             c.get("temperatura_c"),
            "temperatura_minima_c":      c.get("temperatura_minima_7d_c"),
            "humedad_pct":               c.get("humedad_pct"),
            "precio_soja_usd_tn":        p.get("soja"),
            "precio_maiz_usd_tn":        p.get("maiz"),
            "petroleo_wti_usd":          p.get("petroleo_wti"),
            "tipo_cambio":               t.get("usd_oficial_ars"),
            "precio_gasoil_ars":         f.get("gasoil_ars_litro"),
        }

        lecturas = []
        for nombre, valor in mapeo.items():
            # 0 mm de lluvia o temperaturas bajo cero son datos válidos
            if valor is None:
                continue
            if nombre.startswith(("precio_", "petroleo_", "tipo_")) and float(valor) <= 0:
                continue
            lecturas.append(
                LecturaIndicador(nombre, float(valor), fuente="api_publica")
            )
        return lecturas

    # ── Cache interno ─────────────────────────────────────────

    def _to_cache(self, clave: str, datos: dict):
        self._cache[clave] = {"datos": datos, "ts": datetime.now()}

    def _from_cache(self, clave: str) -> Optional[dict]:
        entry = self._cache.get(clave)
        if not entry:
            return None
        if datetime.now() - entry["ts"] > timedelta(minutes=self._cache_minutos):
            return None
        return entry["datos"]

    @staticmethod
    def _describir_clima(codigo: int) -> str:
        """Traduce el WMO weather code a descripción en español."""
        codigos = {
            0:  "Despejado",
            1:  "Mayormente despejado",
            2:  "Parcialmente nublado",
            3:  "Nublado",
            45: "Niebla",
            51: "Llovizna leve",
            53: "Llovizna moderada",
            61: "Lluvia leve",
            63: "Lluvia moderada",
            65: "Lluvia intensa",
            71: "Nieve leve",
            73: "Nieve moderada",
            75: "Nieve intensa",
            80: "Chaparrones leves",
            81: "Chaparrones moderados",
            82: "Chaparrones fuertes",
            95: "Tormenta",
            96: "Tormenta con granizo",
            99: "Tormenta severa con granizo",
        }
        return codigos.get(codigo, f"Código {codigo}")


# ── Demo ──────────────────────────────────────────────────────
if __name__ == "__main__":
    import urllib3
    urllib3.disable_warnings()

    print("\n  ARGO — Conectores de Datos Públicos\n")
    c = ConectorDatos()

    print("  Consultando clima (Open-Meteo)...")
    clima = c.clima_actual(-34.6037, -58.3816, "Buenos Aires")
    print(f"  Temperatura:   {clima.get('temperatura_c', 'N/D')}°C")
    print(f"  Precipitación: {clima.get('precipitacion_mm', 'N/D')} mm")
    print(f"  Viento:        {clima.get('viento_kmh', 'N/D')} km/h")
    print(f"  Condición:     {clima.get('descripcion', 'N/D')}")

    print("\n  Consultando commodities (Yahoo Finance)...")
    p = c.precios_commodities()
    print(f"  Soja:          USD {p.get('soja', 'N/D')}/tn")
    print(f"  Maíz:          USD {p.get('maiz', 'N/D')}/tn")
    print(f"  Petróleo WTI:  USD {p.get('petroleo_wti', 'N/D')}/barril")

    print("\n  Consultando tipo de cambio (BCRA)...")
    tc = c.tipo_cambio_bcra()
    print(f"  USD oficial:   ${tc.get('usd_oficial_ars', 'N/D')} ARS")
    print(f"  Fuente:        {tc.get('fuente')}")

    print("\n  Consultando combustibles (SEPA)...")
    cb = c.precio_combustibles()
    print(f"  Gasoil:        ${cb.get('gasoil_ars_litro', 'N/D')}/litro")

    print("\n  Snapshot completo + conversión a lecturas ARGO...")
    snap = c.snapshot_completo()
    lecturas = c.snapshot_a_lecturas(snap)
    print(f"  Lecturas generadas: {len(lecturas)}")
    for l in lecturas:
        print(f"    {l.nombre:<35} {l.valor:>10.2f}  [{l.fuente}]")
