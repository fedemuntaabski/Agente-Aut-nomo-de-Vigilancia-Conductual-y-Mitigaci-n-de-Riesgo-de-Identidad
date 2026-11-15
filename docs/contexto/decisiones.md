# Arquitectura y decisiones de diseño

Ante cualquier duda, el código es la fuente de verdad.

## Objetivo

Sistema UEBA (User and Entity Behavior Analytics) que calcula en tiempo real un score de riesgo conductual por usuario a partir de eventos de host (filesystem, procesos, aplicaciones, red) y dispara enforcement local según el nivel de riesgo. Es un prototipo funcional de un Proyecto Final Integrador: el foco está en una arquitectura UEBA completa y justificable (captura → decisión → persistencia → visualización → explicabilidad), no en maximizar la precisión del modelo.

## Separación PEP / PDP

- **`agent/` — Policy Enforcement Point.** Corre en el host (solo Windows), captura eventos por polling, los envía a la API y ejecuta la acción que la API decide (terminar proceso, denegar carpeta con `icacls`, alertar). Nunca calcula ni decide el nivel de riesgo. Actúa solo dentro de `DEMO_ROOT`.
- **`api/` — Policy Decision Point.** FastAPI (`api/app/scoring/main.py`). Único lugar con lógica de negocio: combina los modelos en un score híbrido, aplica decaimiento temporal y umbrales, decide `nivel_sugerido` y `accion_id`. Nunca ejecuta acciones sobre el host.
- **`frontend/`** — dashboard de solo lectura más editor de configuración operativa (umbrales, mapeo de acciones, reentrenamiento). Sin lógica de scoring.
- **`scripts/`** — pipeline de entrenamiento offline (`Fase1`–`Fase6`), notebooks de auditoría y herramientas de demo y regresión.

| Responsabilidad | Dueño |
|---|---|
| Captura de eventos, enforcement | agent |
| Score híbrido, decisión de riesgo, configuración | api |
| Estado vivo | Redis |
| Historial | PostgreSQL |
| Visualización | frontend |
| Entrenamiento | scripts |

## Flujo de un evento

```
Host → agent (poll + diff) → POST /eventos → API
  → IsolationForest (agregado diario) + novedad de recurso (primer acceso)
  → ISO calibrado con ≥ 3 días de historia + decaimiento exponencial + regla de piso
  → nivel_sugerido + accion_id
  → Redis (scoring:{uid}, estado vivo) + Postgres (eventos_crudos; historial_scores al cerrar el día)
  → respuesta al agente → enforcement local
  → dashboard (poll cada 2 s): GET /usuarios, /score, /historial
```

Caminos alternativos por variable de entorno: `SCORING_TERCER_MODELO=markov` suma un perfil de Markov por usuario; `SCORING_TERCER_MODELO=lstm` vuelve a la versión 1 (IsolationForest + autoencoder LSTM sobre secuencias de 50 eventos). Ver `estado_modelos.md`.

Redis es la única fuente de verdad operativa. Postgres es un historial append-only y nunca se relee para decidir el score en vivo. El cierre de día es reactivo (se detecta al llegar un evento con fecha nueva para ese uid). El único job periódico de la API es el de reentrenamiento.

## Invariantes

- La separación PEP/PDP.
- Redis como fuente de verdad operativa; Postgres como historial append-only.
- El contrato JSON del evento entre agente y API (`agent/collectors.py`): los modelos se entrenaron contra ese feature set. Cambiarlo implica re-evaluar y reentrenar.
- La API es la única con autoridad para decidir el nivel de riesgo y la única que escribe en Redis o Postgres.
- El frontend no contiene lógica de negocio.
- El agente actúa solo dentro de `DEMO_ROOT`.

## Decisiones de diseño y trade-offs

- **Modelos no supervisados**: no existe un dataset etiquetado con ataques reales para este dominio. IsolationForest cubre el comportamiento agregado por usuario-día; la novedad de recurso cubre el primer acceso a destinos, procesos y carpetas.
- **Default ISO + novedad, sin Markov**: reemplazó al camino ISO + Markov + novedad por costo medido y falta de evidencia admisible de detección del componente de secuencia. Se acepta dejar sin cobertura la sustitución de cuenta (vuelve con `SCORING_TERCER_MODELO=markov`).
- **Retiro del LSTM del default**: el riesgo LSTM concentraba el 95,4 % de su varianza entre usuarios y su cambio diario mediano era 0 (identifica a la persona, no al comportamiento del día); permutar los 50 pasos de la secuencia no cambiaba el ranking (Spearman 0,989). Código y artefactos se conservan detrás de `SCORING_TERCER_MODELO=lstm`.
- **Modelos in-process dentro de la API**, no un microservicio de inferencia: simplicidad sobre escalabilidad.
- **Redis sin eventos crudos**, solo estado agregado por usuario: los eventos individuales no hacen falta para decidir en tiempo real.
- **Explicabilidad por contribución de features (z-score)**: se prioriza poder explicar cada score sobre técnicas más precisas pero opacas.
- **IAM por patrón adaptador** (`api/app/scoring/iam_providers.py`): cada proveedor (`keycloak`, `entra`, `mock`) implementa `resolve(uid) -> (role, department)` y, opcionalmente, `aplicar_riesgo(uid, nivel, revocar_sesiones)`; el cache y el manejo de fallas viven en `iam_service.py`. `iam_mock/` es un IdP simulado para desarrollo; `iam_keycloak/` documenta el Keycloak usado en la demo.
- **`eventos_crudos` guarda el `uid` sin anonimizar**: decisión consciente, no una pieza pendiente.

## Supuestos

- Un agente representa a un único usuario en un único endpoint.
- La diferencia de reloj entre agente y API es mínima (afecta decaimiento y cierre de día).
- Los eventos recibidos se asumen confiables: no hay verificación de integridad activa.

## Convenciones

- Nombres de dominio en español (`uid`, `nivel_sugerido`, `accion_id`, `risk_score_hibrido`, `cobertura`, `umbrales`, `regla_piso`) junto a identificadores técnicos en inglés. Es deliberado.
- Los notebooks `Fase1`→`Fase6` son el pipeline de entrenamiento; los `Auditoria*` son validaciones y no forman parte del pipeline productivo (salvo `Auditoria2_cobertura_cruzada`, que corre antes de Fase6).

## Principios de ingeniería

1. Simplicidad sobre escalabilidad: es un prototipo, no un producto en producción.
2. La separación PEP/PDP no se negocia.
3. Explicabilidad por sobre precisión bruta.
4. Los parámetros de negocio (`w_iso`, `vida_media_dias`, umbrales, `regla_piso`) se cambian solo con evidencia documentada.
5. No sobre-invertir en robustez productiva (mTLS, alta disponibilidad, multi-tenant) sin una decisión explícita.
6. El sistema debe poder demostrarse siempre: los cambios grandes se validan contra `scripts/ensayo_demo_pep.py` y `scripts/demo_exfil.py`.
7. El contrato del evento no se cambia de un solo lado.
8. Transparencia sobre las limitaciones (ver `limitaciones.md`).

## Fuera de alcance

Autenticación real de usuarios finales, soporte multi-OS del agente, detección de "viaje imposible", multi-tenant.
