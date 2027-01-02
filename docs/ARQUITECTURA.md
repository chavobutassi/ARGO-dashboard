# ARGO + SOSTÉN: arquitectura

Una sola aplicación Dash (gunicorn en Render). No hay segunda app ni segundo backend.

| Capa | Archivos | Rol |
|---|---|---|
| Interfaz agro | `dashboard/app.py` | Riesgo, venta, margen, comparador, peso |
| Módulos integrados | `dashboard/ops.py`, `assets/nav.js`, `assets/nav.css` | Navegación y 11 módulos |
| Motor agro | `core/`, `data/` | Scoring, Monte Carlo, conectores reales |
| Motor de sostenimiento | `operaciones/motor.py` | Vistas SQL y simulador de SOSTÉN en Python |
| Datos de sostenimiento | `operaciones/datos.py`, `escenario.json` | Escenario **sintético**, con validación |
| Asistente | `operaciones/asistente.py` | Reglas, solo lectura, sin modelo de IA |
| Acceso opcional | `dashboard/acceso.py` | Clave con `ARGO_PASSWORD` |

## Inventario de SOSTÉN

| Componente | Decisión |
|---|---|
| Vistas SQL (`02_logica.sql`) | Trasladadas a Python; mismos resultados (`tests/test_operaciones.py`) |
| Simulador (JavaScript) | Trasladado a Python |
| Snapshot del escenario | Copiado como fuente de datos sintética |
| Triggers (descuento de stock, alertas) | **No trasladados**: requieren base con escritura |
| API FastAPI y carga de partes | **No trasladadas**: requieren base y usuarios |
| Supabase de SOSTÉN | Sin cambios; ARGO no la usa |
| Calibración con Adjunto IV | Queda en el repositorio `sosten` |

El repositorio `sosten` y su demo siguen intactos.

## Fórmulas

- Autonomía = stock / (consumo de los últimos 7 días cerrados / días operados).
- Semáforo: Crítico (≤ umbral crítico o < 1 día), Bajo (≤ mínimo o < 2), Atención (≤ 50 % del objetivo o < 3).
- Cobertura de flota = Σ capacidad × viajes por día (operativos) / consumo diario.
- Índice de sostenimiento = promedio de min(stock / objetivo, 1).
- Riesgo de ruta = base + viento (≥50: 1, ≥70: 2) + lluvia (≥3 mm: 1; ≥10 mm en ripio o tierra: 2), máximo 5.
- Agotamiento: 2.000 remuestreos del consumo diario observado, sin reposición; mínimo 7 días de datos.

## Módulo de insumos (agro)

El escenario de demostración es agro y ficticio (campos, depósito, gasoil, semilla, fertilizante y
agroquímicos). El motor es el de SOSTÉN; su paridad con las vistas SQL se prueba con el escenario
original en `tests/datos/sosten_original.json`. El simulador escala el consumo con las hectáreas por día.

## Volver atrás

La versión anterior a la fusión está en la rama `respaldo/pre-fusion`. Revertir el merge en
GitHub o desplegar ese commit en Render la restaura. No hubo cambios en bases de datos.

## Datos propios de operaciones

`operaciones/carga.py` procesa un Excel (plantilla descargable) en memoria, sin guardarlo en el
servidor. Valida columnas, números, fechas, unidades, umbrales y duplicados; ante un error no
carga nada. El resultado queda en el navegador (`localStorage`), marcado `origen: real`, y nunca
se mezcla con el escenario sintético. No incluye historial de viajes: esos paneles quedan vacíos.

## Base central (Neon / PostgreSQL)

Activa solo con `DATABASE_URL` y `ARGO_PASSWORD`. Tablas `argo_cargas` y `argo_auditoria`, de solo
agregado (un disparador impide modificar o borrar). Vale la carga más reciente. Las tablas se crean
solas en la primera conexión. Para desactivarla se quita `DATABASE_URL`; los datos quedan en Neon.
