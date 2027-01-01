# Estado del proyecto: ARGO – Integrated Intelligence & Operations Platform

Actualizado: 2027-01-01. **No está terminado** según los criterios de finalización.

## Fases

| Fase | Estado | Detalle |
|---|---|---|
| I Auditoría | Completa | `docs/ARQUITECTURA.md` |
| II Arquitectura | Parcial | App única. Falta base central, usuarios y registro de auditoría |
| III Datos | Parcial | Validación y origen marcado. Operaciones: carga propia desde Excel (origen «real») |
| IV Módulos | Completa en primera versión | 11 módulos con navegación lateral |
| V Motor analítico | Completa sobre datos sintéticos | Autonomía, Monte Carlo, escenarios, sensibilidad, tendencia |
| VI Asistente | Parcial | Consultas por reglas; sin modelo de IA |
| VII Actualización automática | Parcial | Solo clima y granos (cada 20 min, puede atrasarse) |
| VIII Experiencia de usuario | Parcial | Responsive. Faltan inglés e italiano |
| IX Pruebas | Parcial | Unitarias, integración y pantalla. Falta carga sostenida |
| X Despliegue | Parcial | Render, CI y rama de respaldo. Faltan monitoreo y backups de base |

## Bloqueos (requieren decisión o credenciales del dueño)

1. Base central permanente: la gratuita de Render vence; elegir Supabase o plan pago.
2. Modelo de IA: requiere clave de API con costo.
3. Datos reales de operaciones: falta que el dueño cargue su primer archivo (plantilla en Sostenimiento). Se guarda solo en el navegador; compartirlo entre usuarios requiere la base central.
4. Cotización Rosario (`MATBA_USER`, `MATBA_PASSWORD`) y USDA (`USDA_API_KEY`).
5. Índice de Palmer sin fuente automática.
6. Uso comercial: el plan gratuito de Open-Meteo no lo permite.

## Errores abiertos

- GitHub saltea ejecuciones programadas del recolector.
- FAOSTAT responde 404: se muestra tabla de referencia.

## Último despliegue

Fusión de módulos y carga de datos propios desde Excel.

## Próxima tarea

Traducción a inglés de los módulos.
