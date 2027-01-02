# Estado del proyecto: ARGO – Integrated Intelligence & Operations Platform

Actualizado: 2027-01-01. **No está terminado** según los criterios de finalización.

## Fases

| Fase | Estado | Detalle |
|---|---|---|
| I Auditoría | Completa | `docs/ARQUITECTURA.md` |
| II Arquitectura | Parcial | App única. Base central y auditoría en código (`operaciones/base.py`), inactivas hasta configurar Neon. Un solo usuario; faltan cuentas y permisos |
| III Datos | Parcial | Validación y origen marcado. Operaciones: carga propia desde Excel (origen «real») |
| IV Módulos | Completa en primera versión | 11 módulos con navegación lateral |
| V Motor analítico | Completa sobre datos sintéticos | Autonomía, Monte Carlo, escenarios, sensibilidad, tendencia |
| VI Asistente | Parcial | Consultas por reglas; sin modelo de IA |
| VII Actualización automática | Parcial | Solo clima y granos (cada 20 min, puede atrasarse) |
| VIII Experiencia de usuario | Parcial | Responsive, español e inglés (`dashboard/assets/i18n.js`). Falta italiano |
| IX Pruebas | Parcial | Unitarias, integración y pantalla. Falta carga sostenida |
| X Despliegue | Parcial | Render, CI y rama de respaldo. Faltan monitoreo y backups de base |

## Bloqueos (requieren decisión o credenciales del dueño)

1. Base central: elegido Neon (gratuito). Falta que el dueño cree el proyecto y cargue `DATABASE_URL` y `ARGO_PASSWORD` en Render.
2. Modelo de IA: requiere clave de API con costo.
3. Datos reales de operaciones: falta que el dueño cargue su primer archivo (plantilla en Sostenimiento). Se guarda solo en el navegador; compartirlo entre usuarios requiere la base central.
4. Cotización Rosario (`MATBA_USER`, `MATBA_PASSWORD`) y USDA (`USDA_API_KEY`).
5. Índice de Palmer sin fuente automática.
6. Uso comercial: el plan gratuito de Open-Meteo no lo permite.

## Errores abiertos

- GitHub saltea ejecuciones programadas del recolector.
- La traducción cubre los textos revisados en pantalla; mensajes poco frecuentes (errores de carga, avisos) pueden verse en español.
- El simulador usa rótulos de fractura (etapas, camiones areneros) aunque los datos cargados sean de otra actividad.
- FAOSTAT responde 404: se muestra tabla de referencia.

## Corregido en la rama `fix/fallas`

- Panel de precios de Chicago: usa la recolección programada (antes consultaba Yahoo directo) y calcula la variación contra la rueda anterior.
- Venta preliminar: muestra puntos obtenidos sobre puntos evaluados, sin normalizar a 100.
- Librerías: Dash 3.4, Flask 3.1.3, Werkzeug 3.1.9 y requests 2.33.0 (`pip-audit` sin avisos).

## Último despliegue

Fusión de módulos, carga de datos propios desde Excel e inglés.

## Próxima tarea

Verificar la base en producción cuando estén las variables. Registro de ejecuciones y alertas de fallo de la recolección.
