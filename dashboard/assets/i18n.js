/* Idiomas de ARGO. El español es el idioma base; cada otro idioma es un diccionario.
   Traduce solo el texto en pantalla: no toca datos ni cálculos. Lo que no está
   en el diccionario queda en español. */
(function () {
  var DICCIONARIOS = { en: {
 "Insumos": "Supplies",
 "Insumos en los campos": "Field supplies",
 "Campo o depósito": "Field or depot",
 "Depósito central": "Central depot",
 "Hectáreas trabajadas por día": "Hectares worked per day",
 "Camiones de fertilizante operativos": "Operational fertiliser trucks",
 "Despacho urgente de gasoil (litros)": "Urgent diesel delivery (litres)",
 "Semilla de soja": "Soybean seed",
 "Fertilizante": "Fertiliser",
 "Agroquímicos": "Agrochemicals",
 "Camión de fertilizante": "Fertiliser truck",
 "Cisterna de gasoil": "Diesel tanker",
 "Camión de semillas": "Seed truck",
 "Utilitario de agroquímicos": "Agrochemical van",
 "Tractor": "Tractor",
 "Sembradora": "Seeder",
 "Pulverizadora": "Sprayer",
 "Camino rural La Esperanza": "La Esperanza rural road",
 "Alternativa por ripio (La Esperanza)": "Gravel detour (La Esperanza)",
 "Ruta provincial a Don Julio": "Provincial road to Don Julio",
 "Camino a El Ombú": "Road to El Ombú",
 "Acceso a Las Acacias": "Las Acacias access road",
 "Datos: Escenario agro de demostración (SINTÉTICO, ficticio)": "Data: farm demo scenario (SYNTHETIC, fictitious)",
 "Origen: Escenario agro de demostración (ficticio). Generado el #-#-#; las fechas de consumo se corren a hoy. No se actualiza desde una fuente real.": "Origin: farm demo scenario (fictitious). Generated #-#-#; consumption dates are shifted to today. Not updated from any real source.",
  "Sin datos cargados para esta tabla.": "No data loaded for this table.",
  "No cargaste datos de flota: no se puede saber si alcanza.": "No fleet data loaded: cannot tell whether it is enough.",
  "No cargaste datos de rutas.": "No route data loaded.",
  "Sin datos de rutas.": "No route data.",
  "1. Descargá la plantilla. 2. Completala. 3. Subila. Se guarda en la base central: la ve cualquiera que entre con la clave. Las cargas anteriores se conservan.": "1. Download the template. 2. Fill it in. 3. Upload it. It is saved in the central database: anyone with the password sees it. Previous uploads are kept.",
  "La base central no responde: lo que ves puede no ser lo último cargado.": "The central database is not responding: this may not be the latest upload.",
  "No se cargó: la base central no responde. Probá de nuevo.": "Not loaded: the central database is not responding. Try again.",
  "Agua": "Water",
  "Agua potable": "Drinking water",
  "Arena": "Sand",
  "La flota alcanza a reponer.": "The fleet can keep up with resupply.",
  "# equipos no están operativos.": "# units are not operational.",
  "Sin quiebres previstos.": "No stock-outs expected.",
  "# alertas activas y # acciones sugeridas.": "# active alerts and # suggested actions.",
  "ninguna": "none",
  "No hay alertas activas.": "No active alerts.",
  "No hay acciones pendientes.": "No pending actions.",
  "Crítica": "Critical",
  "Alta": "High",
  "Media": "Medium",
  "Baja": "Low",
  "Todavía no hay un análisis agro. Tocá «Actualizar».": "No farm analysis yet. Tap «Refresh».",
  "Análisis agro de ARGO (fuentes reales y cargas manuales)": "ARGO farm analysis (real sources and manual entries)",
  "Ningún riesgo tiene datos suficientes.": "No risk has enough data.",
 "% del stock mínimo": "% of minimum stock",
 "# días": "# days",
 "#d lluvia / #d helada": "#d rain / #d frost",
 "1. Descargá la plantilla. 2. Completala. 3. Subila. Se guarda solo en este navegador; el servidor la procesa y no la conserva.": "1. Download the template. 2. Fill it in. 3. Upload it. It is stored only in this browser; the server processes it and does not keep it.",
 "# de # fuentes al día": "# of # sources up to date",
 "comprobado #/# #:#": "checked #/# #:#",
 "# escenarios que remuestrean el consumo diario de las últimas dos semanas. P#: caso desfavorable. No prevé cambios de plan.": "# scenarios resampling daily consumption from the last two weeks. P#: unfavourable case. Does not foresee changes of plan.",
 "# de # riesgos con datos": "# of # risks with data",
 "# de # riesgos evaluados": "# of # risks assessed",
 "# alertas": "# alerts",
 "# acciones sugeridas": "# suggested actions",
 "ALTO #–#": "HIGH #–#",
 "ATRASADA": "OUTDATED",
 "Acciones priorizadas": "Prioritised actions",
 "Acción": "Action",
 "Actual": "Current",
 "Actualizado #:#": "Updated #:#",
 "Actualizar": "Refresh",
 "Adverso P#": "Adverse P#",
 "Agro — datos reales": "Agriculture — real data",
 "Alertas activas": "Active alerts",
 "Alertas activas (#)": "Active alerts (#)",
 "Alquiler (USD/ha)": "Rent (USD/ha)",
 "Alta aptitud": "High suitability",
 "Alto": "High",
 "Altos": "High",
 "Ambiente": "Environment",
 "Análisis profundo": "Deep analysis",
 "Asistente": "Assistant",
 "Asistente de consultas": "Query assistant",
 "Autonomía por insumo": "Days of supply by item",
 "BAJO": "LOW",
 "BAJO < #": "LOW < #",
 "BAJO #/#": "LOW #/#",
 "Baja aptitud": "Low suitability",
 "Bajo": "Low",
 "Brasil": "Brazil",
 "CRÍTICO > #": "CRITICAL > #",
 "Caida": "Drop",
 "Caida de precio commodity": "Commodity price drop",
 "Caida de precio commodity: BAJO (#)": "Commodity price drop: LOW (#)",
 "Calculá con tus números. Se guardan solo en este navegador. La pizarra local ya descuenta las retenciones: no las restes otra vez.": "Calculate with your own figures. They are stored only in this browser. The local board price is already net of export duties: do not subtract them again.",
 "Calendario": "Calendar",
 "Calendario de siembra y cosecha": "Sowing and harvest calendar",
 "Calidad de datos": "Data quality",
 "Camiones disponibles": "Available trucks",
 "Camiones, silos e índice de Palmer": "Trucks, silos and Palmer index",
 "Camión de químicos": "Chemical truck",
 "Campaña #/#": "Season #/#",
 "Canadá": "Canada",
 "Cancelado": "Cancelled",
 "Capacidad de la flota operativa y consumo diario": "Operational fleet capacity vs daily consumption",
 "Capacidad libre en silo (t)": "Free silo capacity (t)",
 "Capacidad silo libre tn": "Free silo capacity (t)",
 "Capacidad/día": "Capacity/day",
 "Carga (t)": "Load (t)",
 "Cargalos con el dato de hoy; se borran al cerrar la pestaña. Los camiones definen la alerta de logística (menos de #) y la crítica (menos de #). El silo todavía no tiene nivel de alerta.": "Enter today's figures; they are cleared when you close the tab. Trucks set the logistics alert (fewer than #) and the critical one (fewer than #). The silo has no alert level yet.",
 "Cargar datos:": "Enter data:",
 "Catástrofe P#": "Catastrophe P#",
 "Cerrada": "Closed",
 "Clima de las zonas de operación": "Weather in operating areas",
 "Clima — Open-Meteo": "Weather — Open-Meteo",
 "Climatico": "Climate",
 "Cobertura": "Coverage",
 "Comercialización (% ingreso)": "Marketing costs (% of revenue)",
 "Compara los cultivos que completaste en el margen por hectárea. Probá qué pasa si cambia el precio o el rinde.": "Compares the crops you filled in under margin per hectare. Try changes in price or yield.",
 "Comparar cultivos": "Compare crops",
 "Completá rinde, precio y costos directos de al menos dos cultivos.": "Fill in yield, price and direct costs for at least two crops.",
 "Completá rinde, precio y costos directos.": "Fill in yield, price and direct costs.",
 "Condición": "Condition",
 "Consumo vs semana anterior": "Consumption vs previous week",
 "Consumo/día": "Use/day",
 "Consumo: total de los últimos # días sobre días operados.": "Consumption: last # days' total over days operated.",
 "Control de peso del camión": "Truck weight check",
 "Cosecha": "Harvest",
 "Costo logístico": "Logistics cost",
 "Costos directos (USD/ha)": "Direct costs (USD/ha)",
 "Crítico": "Critical",
 "Críticos": "Critical",
 "Datos al #-#-#. Son sugerencias: la decisión es de quien opera. La decisión de venta agro está en Inteligencia agro.": "Data as of #-#-#. These are suggestions: the operator decides. The farm sales decision is under Agri intelligence.",
 "Datos: Escenario de sostenimiento SOSTÉN (SINTÉTICO, ficticio)": "Data: SOSTÉN sustainment scenario (SYNTHETIC, fictitious)",
 "Decisiones": "Decisions",
 "Decisión de venta agropecuaria": "Farm sales decision",
 "Decisión de venta": "Sales decision",
 "Demanda/día": "Demand/day",
 "Demorado": "Delayed",
 "Descargar plantilla": "Download template",
 "Desempeño vs objetivo": "Performance vs target",
 "Disponibilidad de flota": "Fleet availability",
 "Distancia": "Distance",
 "Distribución por nivel": "Distribution by level",
 "Días": "Days",
 "Días hasta agotar sin reposición (Monte Carlo)": "Days to stock-out without resupply (Monte Carlo)",
 "Dólar oficial (ARS/USD)": "Official US dollar (ARS/USD)",
 "Dólar oficial — dolarapi.com": "Official US dollar — dolarapi.com",
 "Ej.: ¿Qué hago ahora?": "E.g.: What should I do now?",
 "El clima real del campo está en Inteligencia agro; el mapa, abajo.": "Real field weather is under Agri intelligence; the map is below.",
 "Elegí el tipo de equipo y cargá la tara.": "Choose the equipment type and enter the tare.",
 "En tránsito": "In transit",
 "Equipo": "Unit",
 "Escenario de operaciones": "Operations scenario",
 "Escenarios Monte Carlo — # # simulaciones": "Monte Carlo scenarios — #,# simulations",
 "Esperado P#": "Expected P#",
 "Estado": "Status",
 "Estado de la ruta, viento y lluvia del día": "Road status, wind and rain today",
 "Estado por categoría": "Status by category",
 "Estados Unidos": "United States",
 "Estrategia cultivo": "Crop strategy",
 "Factores evaluados": "Factors assessed",
 "de # puntos evaluados": "of # assessed points",
 "Fecha: #/#/# #:#": "Date: #/#/# #:#",
 "Sector: AGRO": "Sector: AGRICULTURE",
 "Fecha: #-#-#": "Date: #-#-#",
 "Confianza: Cálculo exacto sobre datos ficticios: no sirve para operar": "Confidence: exact calculation on fictitious data: not valid for operations",
 "Flete (USD/tn)": "Freight (USD/t)",
 "Flete a puerto (ARS/tn)": "Freight to port (ARS/t)",
 "Fletes por zona": "Freight by area",
 "Flota y transporte": "Fleet and transport",
 "Frente": "Site",
 "Fuente: USDA PSD sin datos (falta USDA_API_KEY)": "Source: USDA PSD no data (USDA_API_KEY missing)",
 "Fuente: Yahoo Finance / CBOT": "Source: Yahoo Finance / CBOT",
 "Fuente: tabla de referencia estática (FAOSTAT no disponible)": "Source: static reference table (FAOSTAT unavailable)",
 "Fuera de época": "Out of season",
 "Gasoil": "Diesel",
 "Girasol": "Sunflower",
 "Granos Chicago — Yahoo Finance": "Chicago grains — Yahoo Finance",
 "Granos Rosario — MATBA-ROFEX": "Rosario grains — MATBA-ROFEX",
 "Helada": "Frost",
 "Helada fuera de temporada": "Out-of-season frost",
 "Helada fuera de temporada: BAJO (#)": "Out-of-season frost: LOW (#)",
 "Heladas #d": "Frosts #d",
 "Horas": "Hours",
 "Hoy": "Today",
 "Impacto": "Impact",
 "Indicadores leading vs lagging": "Leading vs lagging indicators",
 "Indice sequia palmer": "Palmer drought index",
 "Información insuficiente para recomendar vender o esperar (se requieren #/# puntos evaluados). Evaluado con #/# puntos posibles: faltan datos (ver factores N/D).": "Not enough information to recommend selling or waiting (#/# assessed points required). Assessed with #/# possible points: data missing (see N/D factors).",
 "Insumo": "Item",
 "Inteligencia Operacional": "Operational Intelligence",
 "Inteligencia agro": "Agri intelligence",
 "Lluvia (mm)": "Rain (mm)",
 "Lluvia #d": "Rain #d",
 "Lluvia #d (mm)": "Rain #d (mm)",
 "Logística": "Logistics",
 "Los # primeros concentran el #% del riesgo total": "The top # account for #% of total risk",
 "MEDIO": "MEDIUM",
 "MEDIO #–#": "MEDIUM #–#",
 "Margen": "Margin",
 "Margen por hectárea": "Margin per hectare",
 "Matriz probabilidad × impacto": "Probability × impact matrix",
 "Maíz": "Corn",
 "Maíz Chicago": "Chicago corn",
 "Maíz Rosario (USD/tn)": "Rosario corn (USD/t)",
 "Media aptitud": "Medium suitability",
 "Medio": "Medium",
 "Mercado": "Market",
 "NO CONFIGURADA": "NOT CONFIGURED",
 "Nivel BAJO": "Level LOW",
 "Nivel: BAJO": "Level: LOW",
 "No operativos": "Not operational",
 "Oferta y demanda mundial": "World supply and demand",
 "Oferta y demanda — USDA": "Supply and demand — USDA",
 "Operacional": "Operational",
 "Operaciones de campo": "Field operations",
 "Operativos": "Operational",
 "Optimista P#": "Optimistic P#",
 "Origen: Escenario de demostración SOSTÉN (ficticio). Generado el #-#-#; las fechas de consumo se corren a hoy. No se actualiza desde una fuente real.": "Origin: SOSTÉN demo scenario (fictitious). Generated #-#-#; consumption dates are shifted to today. Not updated from any real source.",
 "PRELIMINAR": "PRELIMINARY",
 "Continuar con monitoreo de rutina.": "Continue routine monitoring.",
 "Paraguay": "Paraguay",
 "Pareto de impacto": "Impact Pareto",
 "Peso camión": "Truck weight",
 "Petróleo Brent": "Brent oil",
 "Petróleo WTI": "WTI oil",
 "Posición global": "World ranking",
 "Precio": "Price",
 "Precio de mercado (# meses)": "Market price (# months)",
 "Precio maiz usd tn": "Corn price USD/t",
 "Precio soja usd tn": "Soybean price USD/t",
 "Precio neto (USD/tn)": "Net price (USD/t)",
 "Precios CBOT Chicago — variación diaria": "CBOT Chicago prices — daily change",
 "Precipitacion acumulada mm": "Accumulated rainfall mm",
 "Predicción": "Forecast",
 "Preguntar": "Ask",
 "Principal": "Main",
 "Proactivos (leading)": "Leading",
 "Reactivos (lagging)": "Lagging",
 "Probabilidad": "Probability",
 "Producción global maíz": "World corn production",
 "Producción global soja": "World soybean production",
 "Producción global trigo": "World wheat production",
 "Productores — FAOSTAT": "Producers — FAOSTAT",
 "Puerto Rosario": "Port of Rosario",
 "Quiebre": "Stock-out",
 "REFERENCIA": "REFERENCE",
 "Ranking de riesgos": "Risk ranking",
 "Ratio stocks/uso soja": "Soybean stocks-to-use ratio",
 "Recomendación táctica": "Tactical recommendation",
 "Relación soja / maíz": "Soybean / corn ratio",
 "Reposición/día": "Resupply/day",
 "Responde con reglas sobre los datos de la plataforma. No es un modelo de inteligencia artificial y no modifica nada.": "Answers with rules over the platform's data. It is not an artificial intelligence model and changes nothing.",
 "Resumen ejecutivo": "Executive summary",
 "Retenciones (vacío = cronograma del Decreto #/# según la fecha)": "Export duties (empty = Decree #/# schedule by date)",
 "Retenciones — Decreto #/#": "Export duties — Decree #/#",
 "Retención girasol (%)": "Sunflower export duty (%)",
 "Retención maíz (%)": "Corn export duty (%)",
 "Retención soja (%)": "Soybean export duty (%)",
 "Retención trigo (%)": "Wheat export duty (%)",
 "Riesgo": "Risk",
 "Riesgo operacional": "Operational risk",
 "Riesgos": "Risks",
 "Rinde": "Yield",
 "Rinde (qq/ha)": "Yield (qq/ha)",
 "Rosario vs paridad de exportación": "Rosario vs export parity",
 "Rusia": "Russia",
 "Ruta": "Route",
 "Rutas y clima del escenario": "Scenario routes and weather",
 "Ráfaga (km/h)": "Gusts (km/h)",
 "S siembra": "S sowing",
 "C cosecha": "C harvest",
 "punto: desarrollo. Las fechas varían por zona y año. Fuente:": "dot: growth. Dates vary by area and year. Source:",
 "SIN DATO": "NO DATA",
 "SIN DATOS": "NO DATA",
 "SIN DATOS: Demora en logistica de cosecha. No evaluados.": "NO DATA: Harvest logistics delay. Not assessed.",
 "SIN FUENTE": "NO SOURCE",
 "SITREP Ejecutivo": "Executive SITREP",
 "SITUACIÓN CONTROLADA: Incluso en el peor #% de escenarios, el score se mantiene en #/#. Monitoreo rutinario suficiente.": "SITUATION UNDER CONTROL: even in the worst #% of scenarios the score stays at #/#. Routine monitoring is enough.",
 "Score operacional": "Operational score",
 "Score operacional global: #/#": "Overall operational score: #/#",
 "Según estado": "By status",
 "Semi, dos ejes juntos atrás (S#-D#-D#)": "Semi-trailer, tandem rear axles (S#-D#-D#)",
 "Sensibilidad: días de cobertura según el consumo": "Sensitivity: days of cover by consumption level",
 "Sequia": "Drought",
 "Sequia critica": "Critical drought",
 "Sequia critica: BAJO (#)": "Critical drought: LOW (#)",
 "Señales de mercado mundial": "World market signals",
 "Si completás un campo, reemplaza al dato automático. Dejalo vacío para usar la fuente en vivo. Se guardan solo en este navegador.": "A filled field overrides the automatic figure. Leave it empty to use the live source. Stored only in this browser.",
 "Siembra: fin de primavera–verano (nov–ene). Cosecha: otoño (abr–jun).": "Sowing: late spring–summer (Nov–Jan). Harvest: autumn (Apr–Jun).",
 "Simulación": "Simulation",
 "Simulador de reposición a # días": "#-day resupply simulator",
 "Sin alertas activas": "No active alerts",
 "# riesgo(s) sin datos": "# risk(s) without data",
 "Sin datos (no evaluados): Demora en logistica de cosecha": "No data (not assessed): Harvest logistics delay",
 "Sin datos del USDA": "No USDA data",
 "Sin disparos activos": "No active triggers",
 "Sin fuente automática": "No automatic source",
 "Sin riesgos altos ni críticos entre los evaluados.": "No high or critical risks among those assessed.",
 "Situación operacional": "Operational situation",
 "Soja": "Soybean",
 "Soja Chicago": "Chicago soybean",
 "Soja Chicago (ref.)": "Chicago soybean (ref.)",
 "Soja Rosario (USD/tn)": "Rosario soybean (USD/t)",
 "Soja en enero: época de siembra": "Soybean in January: sowing season",
 "Soja en enero: época de siembra.": "Soybean in January: sowing season.",
 "Solo controla el peso total. También se pesa cada eje, y puentes o rutas provinciales pueden tener límites menores. Fuente: Decreto #/#.": "Checks gross weight only. Each axle is also weighed, and bridges or provincial roads may have lower limits. Source: Decree #/#.",
 "Sostenimiento": "Sustainment",
 "Spread Brent-WTI: USD #/barril": "Brent-WTI spread: USD #/barrel",
 "Spread elevado indica tensión en mercados de crudo internacional. Impacto potencial en costos de exportación marítima.": "A wide spread signals tension in international crude markets. Possible impact on sea export costs.",
 "Stock actual y consumo de los últimos # días": "Current stock and last # days' consumption",
 "Stocks finales soja": "Soybean ending stocks",
 "Stocks soja: N/D": "Soybean stocks: N/A",
 "Subir Excel": "Upload Excel",
 "Sustento": "Basis",
 "Tara, camión vacío (t)": "Tare, empty truck (t)",
 "Temperatura minima c": "Minimum temperature °C",
 "Tipo": "Type",
 "Tipo cambio": "Exchange rate",
 "Tipo de cambio": "Exchange rate",
 "Top # productores mundiales": "Top # world producers",
 "Top # productores": "Top # producers",
 "Total de riesgos monitoreados: #": "Risks monitored: #",
 "Críticos: #": "Critical: #",
 "Altos: #": "High: #",
 "Trigo": "Wheat",
 "Trigo Chicago": "Chicago wheat",
 "Trigo Rosario (USD/tn)": "Rosario wheat (USD/t)",
 "Tus datos de logística": "Your logistics data",
 "USD Oficial": "Official USD",
 "Usar mis datos": "Use my data",
 "Validación: sin errores (duplicados, negativos, umbrales, unidades).": "Validation: no errors (duplicates, negatives, thresholds, units).",
 "Valores manuales (opcional)": "Manual values (optional)",
 "Variante": "Detour",
 "Venta": "Sale",
 "Ventana logística (# días)": "Logistics window (# days)",
 "Ver decisiones →": "See decisions →",
 "Ver riesgos →": "See risks →",
 "Viajes sin entregar": "Undelivered trips",
 "Volver a la demostración": "Back to the demo",
 "Zona": "Area",
 "Zonas agrícolas": "Farming areas",
 "aptitud de suelo": "soil suitability",
 "flete a Rosario": "freight to Rosario",
 "acción inmediata": "immediate action",
 "agro": "agriculture",
 "ej. #": "e.g. #",
 "en vivo": "live",
 "frecuencia: anual": "frequency: yearly",
 "frecuencia: cada # min (puede atrasarse)": "frequency: every # min (may lag)",
 "frecuencia: cuando cambia": "frequency: when it changes",
 "frecuencia: diaria": "frequency: daily",
 "frecuencia: manual": "frequency: manual",
 "frecuencia: mensual": "frequency: monthly",
 "registros: #": "records: #",
 "Se muestra una tabla fija cargada en el código": "A fixed table stored in the code is shown",
 "Sin recolección programada; se consulta directo": "No scheduled collection; queried directly",
 "Actualizar a mano si cambia la norma": "Update by hand if the rule changes",
 "Faltan MATBA_USER y MATBA_PASSWORD": "MATBA_USER and MATBA_PASSWORD missing",
 "La fuente no informa la fecha del precio": "The source does not give the price date",
 "Consulta directa, sin recolección programada": "Direct query, no scheduled collection",
 "No puntúan; cargar el flete vigente a mano": "Not scored; enter current freight by hand",
 "Falta USDA_API_KEY": "USDA_API_KEY missing",
 "motor de análisis operacional": "operational analysis engine",
 "objetivo": "target",
 "obligatorio": "required",
 "opcional": "optional",
 "revisión requerida": "review required",
 "según calendario": "per calendar",
 "sin dato": "no data",
 "zona alerta": "alert zone",
 "zona crítica": "critical zone",
 "zona ok": "ok zone",
 "¿La flota alcanza a reponer?": "Can the fleet keep up with resupply?",
 "¿Qué me conviene sembrar?": "What should I sow?",
 "¿Qué hago ahora?": "What should I do now?",
 "¿Qué se queda sin stock primero?": "What runs out first?",
 "¿Alcanza la flota?": "Is the fleet enough?",
 "¿Cómo están las rutas?": "How are the roads?",
 "Comparar consumo con la semana anterior": "Compare consumption with last week",
 "¿Cuál es el riesgo agro?": "What is the farm risk?",
 "Informe de situación": "Situation report",
 "▼ Ver análisis completo": "▼ See full analysis",
 "● #/# indicadores con dato actual": "● #/# indicators with current data",
 "⚠ Datos sintéticos: escenario ficticio de demostración": "⚠ Synthetic data: fictitious demo scenario",
 "No hay acciones pendientes con estos datos.": "No pending actions with this data.",
 "No hay viajes pendientes.": "No pending trips.",
 "No hay datos para responder eso.": "No data to answer that.",
 "Se muestran los datos de demostración.": "Showing demo data.",
 "No se cargó. Corregí esto:": "Not loaded. Fix this:",
 "Archivo validado: columnas, números, fechas, unidades y duplicados.": "File validated: columns, numbers, dates, units and duplicates.",
 "Datos de operaciones": "Operations data",
 "Habilitada": "Open",
 "Restringida": "Restricted",
 "Atención": "Watch",
 "Aceptable": "Acceptable",
 "Óptimo": "Optimal",
 "Operativo": "Operational",
 "Mantenimiento preventivo": "Preventive maintenance",
 "Mantenimiento correctivo": "Corrective maintenance",
 "Fuera de servicio": "Out of service",
 "Pendiente": "Pending",
 "Entregado": "Delivered",
 "Programado": "Scheduled",
 "Sin consumos suficientes para simular este frente.": "Not enough consumption data to simulate this site.",
 "Sin consumos en los últimos # días: no se puede proyectar.": "No consumption in the last # days: cannot project.",
 "Sin datos": "No data",
 "Tu archivo de operaciones (datos reales cargados)": "Your operations file (real data loaded)",
 "Según lo que cargaste; ARGO valida el formato, no la veracidad": "As you entered it; ARGO validates format, not truth"
} };
  var PATRONES = { en: [
 [
  "^Priorizar despacho de (.+) a (.+): cubre ([\\d.]+) días \\(quiebre estimado ([\\d/]+)\\)\\.$",
  "Prioritise {0} delivery to {1}: covers {2} days (stock-out expected {3})."
 ],
 [
  "^Desviar el tráfico de (.+) por (.+) \\(\\+(\\d+) km, \\+(\\d+) min por viaje\\)\\.$",
  "Reroute traffic from {0} via {1} (+{2} km, +{3} min per trip)."
 ],
 [
  "^Reforzar flota de (.+) para (.+): la capacidad operativa cubre el (\\d+)% del consumo \\((.+)/día de déficit\\)\\.$",
  "Reinforce the {0} fleet for {1}: operational capacity covers {2}% of consumption ({3}/day shortfall)."
 ],
 [
  "^Priorizar despacho de (.+): cubre ([\\d.]+) días \\(quiebre estimado ([\\d/]+)\\)\\.$",
  "Prioritise {0} delivery: covers {1} days (stock-out expected {2})."
 ],
 [
  "^(.+) se queda sin (.+) en ([\\d.]+) días si no se repone\\.$",
  "{0} runs out of {1} in {2} days without resupply."
 ],
 [
  "^El campo se queda sin (.+) en ([\\d.]+) h\\.$",
  "The field runs out of {0} in {1} h."
 ],
 [
  "^(.+) opera en condiciones normales \\((\\d+)/100\\)\\.$",
  "{0} is operating normally ({1}/100)."
 ],
 [
  "^El factor (.+) concentra el mayor peso de riesgo \\((\\d+)% del total\\)\\.$",
  "The {0} factor carries the most risk weight ({1}% of total)."
 ],
 [
  "^Score parcial: (\\d+) de (\\d+) riesgos tienen datos\\.$",
  "Partial score: {0} of {1} risks have data."
 ],
 [
  "^Ratio precio soja/maíz en ([\\d.]+)x\\. Por debajo de ([\\d.]+)x el maíz ofrece mejor retorno relativo por hectárea\\.$",
  "Soybean/corn price ratio at {0}x. Below {1}x corn offers a better relative return per hectare."
 ],
 [
  "^Relación soja/maíz: ([\\d.]+)x — favorable a maíz$",
  "Soybean/corn ratio: {0}x — favours corn"
 ],
 [
  "^(.+) #(\\d+) productor mundial de (.+)$",
  "{0} #{1} world producer of {2}"
 ],
 [
  "^(.+) MM tn — (.+)% de la producción global\\. Cualquier variación en clima o política cambiaria impacta directamente el precio mundial\\. \\(Cifra de referencia fija: FAOSTAT no disponible\\.\\)$",
  "{0} million t — {1}% of world production. Any change in weather or exchange policy moves the world price directly. (Fixed reference figure: FAOSTAT unavailable.)"
 ],
 [
  "^CBOT USD (.+)/tn · percentil (\\d+) \\(rango USD (.+)\\)$",
  "CBOT USD {0}/t · percentile {1} (range USD {2})"
 ],
 [
  "^Índice de abastecimiento (\\d+) % — (.+)$",
  "Supply index {0} % — {1}"
 ],
 [
  "^Índice hídrico \\((\\d+) días\\)$",
  "Water index ({0} days)"
 ],
 [
  "^Tus datos cargados · último consumo: (.+)$",
  "Your loaded data · last consumption: {0}"
 ],
 [
  "^Cargado: (\\d+) campos, (\\d+) insumos, (\\d+) días de consumo\\.$",
  "Loaded: {0} fields, {1} items, {2} days of consumption."
 ],
 [
  "^(.+): (.+) cubre ([\\d.]+) días \\((.+)\\)$",
  "{0}: {1} covers {2} days ({3})"
 ],
 [
  "^(.+): la flota repone el (\\d+)% de (.+)$",
  "{0}: the fleet resupplies {1}% of {2}"
 ],
 [
  "^(.+): (.+) \\(riesgo (\\d) de (\\d)\\)$",
  "{0}: {1} (risk {2} of {3})"
 ],
 [
  "^(.+), (.+): ([+-][\\d.]+)% contra la semana anterior; ([+-][\\d.]+)% contra el plan$",
  "{0}, {1}: {2}% vs previous week; {3}% vs plan"
 ],
 [
  "^(.+), (.+): ([+-][\\d.]+)% contra la semana anterior$",
  "{0}, {1}: {2}% vs previous week"
 ],
 [
  "^Primer quiebre: (.+) en (.+) \\(([\\d.]+) días\\)\\.$",
  "First stock-out: {0} at {1} ({2} days)."
 ],
 [
  "^Rutas cerradas: (.+)\\.$",
  "Closed roads: {0}."
 ],
 [
  "^No sé responder eso\\. Probá con: (.+)$",
  "I can't answer that. Try: {0}"
 ],
 [
  "^(Crítica|Alta|Media|Baja): (.+)$",
  "{0}: {1}"
 ]
] };
  var CLAVE = "argo-idioma", idioma = "es";
  try { idioma = localStorage.getItem(CLAVE) || "es"; } catch (e) {}
  var NUM = /\d+(?:[.,]\d+)?/g;
  var dic = {}, patrones = [];
  Object.keys(DICCIONARIOS[idioma] || {}).forEach(function (k) {
    dic[k.replace(NUM, "#").toLowerCase()] = [k, DICCIONARIOS[idioma][k]];
  });
  (PATRONES[idioma] || []).forEach(function (p) { patrones.push([new RegExp(p[0], "i"), p[1]]); });

  function directo(t) {
    var e = dic[t.replace(NUM, "#").toLowerCase()];
    if (!e) return null;
    var nums = t.match(NUM) || [], i = 0;
    var out = e[1].replace(/#/g, function () { return i < nums.length ? nums[i++] : "#"; });
    var c = t.charAt(0);
    if (t === t.toUpperCase() && t !== t.toLowerCase() && t.length > 3) out = out.toUpperCase();
    else if (c !== c.toUpperCase()) out = out.charAt(0).toLowerCase() + out.slice(1);
    return out;
  }
  function traducir(t, n) {
    var r = directo(t);
    if (r !== null) return r;
    for (var i = 0; i < patrones.length; i++) {
      var m = t.match(patrones[i][0]);
      if (m) return patrones[i][1].replace(/\{(\d)\}/g, function (_, k) {
        return traducir(m[+k + 1], 1);
      });
    }
    var cortes = [/(\n+)/, /( {2,})/, /( [·|—] )/, /(?<=\.)( +)/];
    for (var c = n || 0; c < cortes.length; c++) {
      var partes = t.split(cortes[c]);
      if (partes.length > 1) return partes.map(function (p, j) {
        return j % 2 ? p : traducir(p, 0);
      }).join("");
    }
    return t;
  }
  function texto(n) {
    var p = n.parentNode;
    if (!p || p.nodeName === "SCRIPT" || p.nodeName === "STYLE" || p.nodeName === "TEXTAREA") return;
    var v = n.nodeValue, t = v.trim();
    if (!t || v === n._argo) return;
    var r = traducir(t);
    if (r !== t) { n._argo = v.replace(t, r); n.nodeValue = n._argo; }
  }
  function recorrer(raiz) {
    if (raiz.nodeType === 3) return texto(raiz);
    if (raiz.nodeType !== 1) return;
    var w = document.createTreeWalker(raiz, NodeFilter.SHOW_TEXT), n;
    while ((n = w.nextNode())) texto(n);
    raiz.querySelectorAll("input[placeholder]").forEach(function (e) {
      var r = traducir(e.placeholder);
      if (r !== e.placeholder) e.placeholder = r;
    });
  }
  function selector() {
    var nav = document.querySelector(".argo-nav");
    if (!nav || document.getElementById("argo-idioma")) return;
    // Fuera del menú: en el celular el menú se desliza y lo escondería
    var s = document.createElement("select");
    s.id = "argo-idioma";
    s.setAttribute("aria-label", "Idioma / Language");
    [["es", "Español"], ["en", "English"]].forEach(function (o) {
      s.add(new Option(o[1], o[0], false, o[0] === idioma));
    });
    s.onchange = function () {
      try { localStorage.setItem(CLAVE, s.value); } catch (e) {}
      location.reload();
    };
    document.body.appendChild(s);
  }
  function iniciar() {
    document.documentElement.lang = idioma;
    new MutationObserver(function (cambios) {
      selector();
      if (idioma === "es") return;
      cambios.forEach(function (c) {
        if (c.type === "characterData") texto(c.target);
        else c.addedNodes.forEach(recorrer);
      });
    }).observe(document.body, { childList: true, subtree: true, characterData: true });
    selector();
    if (idioma !== "es") recorrer(document.body);
  }
  if (document.body) iniciar(); else document.addEventListener("DOMContentLoaded", iniciar);
  window.argoTraducir = traducir;
})();
