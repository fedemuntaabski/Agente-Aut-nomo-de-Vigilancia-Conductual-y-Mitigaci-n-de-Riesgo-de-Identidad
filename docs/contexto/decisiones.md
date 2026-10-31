# Decisiones de diseño

Movido desde `CLAUDE.md` sin cambios de texto. Ante duda, el código manda.

## Decisiones de diseño y trade-offs aceptados

- **IsolationForest + LSTM autoencoder**: cubren dos tipos de anomalía (comportamiento agregado vs. patrones temporales en secuencia) con modelos no supervisados, porque no existe dataset etiquetado. Si en el futuro aparece uno, se evalúa como adición, no como reemplazo silencioso del enfoque actual.
- **Modelos in-process dentro de la API**, no microservicio de inferencia separado: simplicidad arquitectónica priorizada sobre escalabilidad — no se justifica para este alcance.
- **Redis sin persistir eventos crudos**, solo estado agregado por usuario: los eventos históricos no son necesarios para decidir en tiempo real; se acepta perder el detalle individual a cambio de latencia baja y simplicidad.
- **Default ISO + novedad, sin Markov (noveno `/goal`, `66_markov_retiro.md`)**: reemplaza al camino de abajo por costo medido y falta de evidencia admisible, no porque Markov no detecte. Se acepta dejar la sustitución de cuenta sin cobertura. El gate ya ve la novedad.
- **Default ISO + Markov + novedad de recurso, medido por partes (sexto a octavo `/goal`, `docs/revision_modelos_20261028/57_veredicto_goal7.md`, `63_cierre_pendientes.md`)**: reemplaza a IsolationForest + LSTM en el camino por defecto, sin cambiar EC2. Se acepta que el gate RF-21 no vea la novedad (4,47 % contra 5,37 % en CLUE DEV) y que el piso Markov siga activo: ambas cosas las decide el autor.
- **XAI basado en contribución de features (z-score)**: la explicabilidad se prioriza sobre técnicas de mayor precisión pero más opacas — es un objetivo de evaluación del PFI, no un añadido cosmético.

## Supuestos de diseño

- Un agente representa un único usuario, sobre un único endpoint.
- El reloj del agente y el de la API tienen una diferencia asumida mínima (afecta el cálculo de decay y de cierre de día).
- Los eventos recibidos por la API se asumen confiables — no hay verificación de integridad activa.
- El agente se asume ya autenticado frente a la API. No hay proceso de bootstrap de identidad.

## Convenciones propias

- Nomenclatura de dominio en español (`uid`, `nivel_sugerido`, `accion_id`, `risk_score_hibrido`, `cobertura`, `umbrales`, `regla_piso`) mezclada con identificadores técnicos en inglés. Es deliberado, no inconsistencia: el negocio se nombra en español, el código sigue convenciones habituales de Python/TypeScript.
- Toda escritura a Redis o Postgres pasa exclusivamente por la API — ningún otro componente accede directo a esas bases.
- Los notebooks numerados por fase (`Fase1`→`Fase6`) son el pipeline secuencial de entrenamiento; `Auditoria*` son notebooks de validación, no forman parte del pipeline productivo.

## Filosofía de ingeniería para este proyecto

1. Simplicidad sobre escalabilidad: es un prototipo de alcance PFI, no un producto en producción.
2. La separación PEP/PDP es innegociable.
3. Explicabilidad por sobre precisión bruta: todo cambio de modelo debe preservar la capacidad de explicar el resultado (XAI).
4. Cambios a parámetros de negocio requieren evidencia documentada, no intuición.
5. No sobre-invertir en robustez productiva que el alcance no pide (mTLS, HA, multi-tenant) sin una decisión consciente y documentada.
6. El sistema debe permanecer siempre demo-able: validar cambios grandes contra `scripts/ensayo_demo_pep.py` y `scripts/demo_exfil.py`.
7. Modelos no supervisados por defecto, salvo que se incorpore explícitamente un dataset etiquetado.
8. El contrato del evento es frágil: no se cambia aisladamente del lado del agente.
9. Extender antes que reescribir (ver historial de iteración del agente en `docs/agente/ronda1_agente_cambios.md` y `ronda2_agente_cambios.md`).
10. Transparencia sobre limitaciones conocidas: nunca asumir que una simplificación de alcance es production-ready.
11. Minimizar dependencias nuevas: resolver primero con el stack ya presente.

## Discrepancias conocidas con el README

Actualizado: la afirmación anterior de esta sección (README mencionando anonimización/HMAC/"Impossible Travel" activos) ya no es cierta — el README fue reescrito y no contiene esas menciones (verificado por grep, cero coincidencias). Los módulos de seguridad que el README listaba (`api/app/security/`, `api/security/`) se eliminaron por no estar integrados (ver bullet de anonimización/HMAC arriba). Ante una discrepancia entre README y código, el código es la fuente de verdad.

La documentación de arquitectura se separó en una carpeta por subsistema bajo `docs/`: `docs/agente/`, `docs/api/`, `docs/frontend/`, `docs/data/`, `docs/models/` y `docs/scripts/` — cada una con su propio `arquitectura_*.md`. `docs/data/` cubre datasets crudos/derivados, `docs/models/` los artefactos de modelo entrenados (con la trampa de nombres `models/` vs `scripts/models/` documentada ahí), y `docs/scripts/` el pipeline offline y las herramientas de demo/regresión. Ver `docs/README.md` para un índice completo de qué documento sirve para qué.

## Fuera de alcance de este documento

- **`ml_core/` eliminado (2026-10-17)**: era un stub sin uso ("dummy sessionization", ningún archivo lo importaba) que declaraba `imbalanced-learn` sin usarlo; un revisor lo leyó como indicio de SMOTE/balanceo. Se borró junto con `Dockerfile.ml_core` y su servicio en `docker-compose` (recuperable desde git). El entrenamiento es solo `scripts/Fase1`–`Fase6`, no supervisado, sin balanceo ni datos generados.
- **`data/`**: el dataset activo que alimenta el pipeline vigente es CLUE-LDS (`data/clue.json`); LANL es un remanente de una iteración anterior, no consumido por `Fase1`–`Fase6` (ver `docs/data/arquitectura_data.md`). CLUE-LDS son datos reales de la plataforma de almacenamiento en la nube hBOX de Huemer Group (Viena), 2017-07-07 a 2022-09-29, ~50 M de eventos, identificadores seudonimizados con nombres descriptivos (ej. `old-pink-crane-sharedealer`); licencia CC BY 4.0. Cita: Landauer, M.; Skopik, F.; Höld, G.; Wurzenberger, M. (2022). Cloud-based User Entity Behavior Analytics Log Data Set. Zenodo. DOI 10.5281/zenodo.7119953; paper asociado: IEEE BigData 2022, DOI 10.1109/BigData55660.2022.10020672.

## Roadmap

Sin definir formalmente todavía: autenticación real, soporte multi-OS del agente, CI, "Impossible Travel", multi-tenant. No asumir ninguno de estos como planeado ni descartado — confirmar con el autor antes de implementar.

