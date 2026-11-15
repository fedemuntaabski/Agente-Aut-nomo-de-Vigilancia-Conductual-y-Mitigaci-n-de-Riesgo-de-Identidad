# Índice de `docs/`

Ante cualquier discrepancia entre un documento y el código, el código es la fuente de verdad.

## Contexto general — [`contexto/`](contexto/)

| Documento | Contenido |
|---|---|
| [contexto/decisiones.md](contexto/decisiones.md) | Arquitectura PEP/PDP, flujo de un evento, invariantes, decisiones de diseño, supuestos |
| [contexto/estado_modelos.md](contexto/estado_modelos.md) | Modelos en el camino por defecto y alternativos, métricas vigentes, gate de promoción |
| [contexto/limitaciones.md](contexto/limitaciones.md) | Limitaciones deliberadas o aceptadas |
| [contexto/configuracion.md](contexto/configuracion.md) | Constantes fijas, configuración en runtime y variables de entorno |
| [contexto/testing.md](contexto/testing.md) | Suites, CI y cobertura |
| [contexto/glosario_dominio.md](contexto/glosario_dominio.md) | Términos de dominio |

## Arquitectura por subsistema

| Documento | Subsistema |
|---|---|
| [agente/arquitectura_agent.md](agente/arquitectura_agent.md) | `agent/`: PEP, colectores, enforcement |
| [api/arquitectura_api.md](api/arquitectura_api.md) | `api/`: PDP, scoring híbrido, endpoints, Redis/Postgres |
| [api/decaimiento_temporal.md](api/decaimiento_temporal.md) | Decaimiento exponencial del score |
| [api/xai_y_reentrenamiento.md](api/xai_y_reentrenamiento.md) | Explicabilidad (top-3 features por z-score) y reentrenamiento |
| [api/dependencias_upstash_supabase.md](api/dependencias_upstash_supabase.md) | Redis (Upstash) y Postgres (Supabase): conectividad y degradación |
| [frontend/arquitectura_frontend.md](frontend/arquitectura_frontend.md) | `frontend/`: dashboard y editor de configuración |
| [frontend/explicabilidad_vista_por_que.md](frontend/explicabilidad_vista_por_que.md) | Vista "¿Por qué este nivel?" |
| [scripts/arquitectura_scripts.md](scripts/arquitectura_scripts.md) | `scripts/`: pipeline offline, demo, regresión |
| [data/arquitectura_data.md](data/arquitectura_data.md) | `data/`: datasets crudos y derivados |
| [models/arquitectura_models.md](models/arquitectura_models.md) | `models/` y `scripts/models/`: artefactos de modelo |
| [infra/arquitectura_aws.md](infra/arquitectura_aws.md) | Despliegue en AWS |
| [infra/runbook_demo.md](infra/runbook_demo.md) | Runbook de la demo en la nube |
| [diagramas/](diagramas/) | Diagramas UML (fuente LaTeX y PDF) |

## Requerimientos y evaluación

| Documento | Contenido |
|---|---|
| [requerimientos/](requerimientos/) | Requerimientos, casos de uso e historias de usuario (v7.5) y cambios v7.6 |
| [piloto_optc.md](piloto_optc.md) | Piloto de transferencia sobre DARPA OpTC |
| [etiquetado/](etiquetado/) | Etiquetado provisional de CLUE DEV: protocolo, etiquetas, planilla del analista y resultado |

Informes de auditoría de código (cobertura, seguridad, notificaciones, modelo): [`../informes_codigo_e75/`](../informes_codigo_e75/).
