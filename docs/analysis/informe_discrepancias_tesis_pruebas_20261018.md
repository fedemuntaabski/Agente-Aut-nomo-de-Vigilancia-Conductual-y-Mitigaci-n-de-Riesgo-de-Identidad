# Informe de discrepancias: tesis (requerimientos y pruebas) vs. código (2026-10-18)

Alcance: `G:\Latex\PFI-Latex\chapters\requerimientos.tex` (cap. 4) y `pruebas.tex` (cap. 10) contra el repo. Solo lectura: no se modificó ningún `.tex`. Las rutas `pruebas.tex:N` son líneas del LaTeX.

Convención: **[CORREGIR]** la tesis dice algo desactualizado o incorrecto; **[AGREGAR]** falta un dato que el repo ya tiene; **[ACLARAR]** el texto es correcto pero ambiguo; **[OK]** verificado.

## 1. Conteo de pruebas y cobertura

| Ítem | Tesis | Repo hoy | Estado |
|---|---|---|---|
| Pruebas API | 353 (`pruebas.tex:55,68,90`) | **397** (`pytest api/tests --collect-only`, 2026-10-18) | [CORREGIR] |
| Pruebas agente | 177 (`pruebas.tex:55,70,94`) | **177** (`pytest agent/tests --collect-only`) | [OK] |
| Total | 530 (`pruebas.tex:55,653`; `conclusiones.tex:57`) | **574** | [CORREGIR] |
| Archivos de test API / agente | 35 / 14 (`pruebas.tex:68,70`) | 41 / 12 archivos `test_*.py` (conteo por glob; el de agente 12 vs 14 de la tesis hay que reconciliar contando `conftest`/helpers) | [CORREGIR] tras recontar |
| Cobertura API / agente | 93,9 % / 89,3 % (`pruebas.tex:126-143`) | Medida el 10-oct con 353 pruebas; los +44 tests de la API no están reflejados | [CORREGIR]: volver a correr `scripts/cobertura_local.ps1` |
| Ejecución con modelos | 353 passed, 0 skipped (`pruebas.tex:90`) | No re-ejecutada en esta auditoría | Re-ejecutar y actualizar tabla de `pruebas.tex:79-100` |
| Config CI sin modelos | 326 passed / 18 skipped (`pruebas.tex:92,102`) | No re-ejecutada | Re-ejecutar |

Notas:
- Un `grep -c "def test_"` da ~290 (API) y ~142 (agente): subcuenta porque no expande `parametrize`. Usar siempre `pytest --collect-only`.
- Texto propuesto (`pruebas.tex:55`): "574 pruebas automatizadas, 397 de la API y 177 del agente" (cifra a confirmar con la ejecución completa antes de pegar).
- `pruebas.tex:614` ("agregar 66 pruebas a la API y 66 al agente") no declara el conteo previo; conviene sumar "de X a Y".

## 2. CI de GitHub Actions (`.github/workflows/ci.yml`)

- [OK] 4 jobs (`frontend`, `api`, `agent-windows`, `infra`), disparados en `push` y `workflow_dispatch`; umbrales 74 % (API, líneas+ramas combinadas) y 85 % (agente, líneas) coinciden con `pruebas.tex:104-113`.
- [AGREGAR] El job `api` ignora 4 archivos que necesitan artefactos de modelo (`test_health_ready`, `test_historial_scores_explicacion`, `test_hybrid_service_backdated`, `test_reload_artifacts_endpoint`) y además corre 4 archivos de `agent/tests` sin dependencia del SO (`test_no_reversible`, `test_confirmacion_estado`, `test_event_buffer_oserror`, `test_event_factory_contract`). Verificar que `pruebas.tex:104-113` los mencione.
- [ACLARAR] Los comentarios del workflow dicen 78,1 % medido sin artefactos para el umbral de 74 %; el texto de la tesis (`pruebas.tex:146`) ya aclara que es una red contra regresiones, no evidencia. Coherente.
- [OK] CI no corre `run_regression_test.py` ni el e2e PDP→PEP (`pruebas.tex:113`).
- [AGREGAR] `infra` valida solo `terraform fmt/validate`: nunca hizo `plan/apply` en CI (el despliegue AWS es manual). Útil para el apartado AWS (ver §5).

## 3. Mapeo requerimientos → pruebas (`pruebas.tex:166-170` vs `requerimientos.tex`)

1. **RNF-11 (explicabilidad)** figura como "Prueba automatizada" (`pruebas.tex:166`) pero `requerimientos.tex:252` lo declara **Parcial** (cubre IsolationForest; LSTM sin explicación). [CORREGIR]: mover a "Prueba parcial", con la misma salvedad.
2. **RNF-09 (cadena de hashes)** está bien en "verificación manual" (`pruebas.tex:170`) y `requerimientos.tex:248` coincide ("sin test automatizado"). [OK]. Es también el trabajo futuro de `conclusiones.tex:141`.
3. **RF-31** aparece como automatizado (`pruebas.tex:166`, rango "RF-27 a RF-31") y `requerimientos.tex:131` lo marca "Implementado (ver nota a)", pero `pruebas.tex` solo menciona de pasada "notificaciones con y sin modelo de lenguaje" (l.68). [AGREGAR]: nombrar el archivo (`test_notificaciones_gemini.py`, 13 tests; `test_notificaciones_smtp.py`, 6).
4. **HU y CU sin mapeo**: ninguna historia de usuario (HU-01..16) ni caso de uso (CU-01..04) está relacionada con casos de prueba; el mapeo solo existe a nivel RF/RNF. [AGREGAR]: tabla compacta CU→pruebas, p. ej. CU-01 → `test_e2e_pdp_pep`, `test_iam_eventos`, `test_require_agent_key`; CU-02 → `test_historial_scores_explicacion`, `test_auditoria_api`; CU-03 → `test_gate_promocion`, `test_reentrenamiento_scheduler_decision`, `test_reentrenamiento_backup`, `test_rf22_log_reentrenamiento_y_lecturas`; CU-04 → `test_cu04_aprendizaje`, `test_config_aprendizaje_put`.
5. **RF-08** (ejecución real de acciones) correctamente manual (`pruebas.tex:170`); aun así `agent/tests/test_enforcement_revert.py` (17 tests) prueba la lógica con enforcer falso. [AGREGAR] la mención para no dar la impresión de cero cobertura automatizada.
6. **RF-21 (gate)**: 12 tests en `test_gate_promocion.py` (coincide con `producto.tex:89`). [OK].
7. Auth por agente y sesión (RNF-03): `test_require_agent_key` (14), `test_auth_agente` (11), `test_sesion_dashboard` (9), `test_auth_login` (6), `test_manage_agent_key` (3). Verificar que RNF-03 cite estos nombres.

## 4. Benchmark de modelos (`pruebas.tex:405-518`)

- [OK] Partición: 123 víctimas, DEV 63 (62 válidas) y HOLDOUT 60 (57 válidas); coincide con `data/benchmark/ampliado/manifest.json` y `docs/analysis/informe_final_modelos.md` §4.3.
- [OK] Corte `2021-08-02` (Isolation Forest) y 47/57 víctimas HOLDOUT in-sample para el LSTM.
- [ACLARAR] `pruebas.tex:491` ("sin decaimiento": 0,08 / 0,05 / 0,07) **no es una inconsistencia**: coincide con la columna "híbrido sin decaimiento ≥ alto" de la Tabla 5.3 del informe final (`informe_final_modelos.md:143-147`). Lo que falta es que la tabla `tab:bench-fpr` no tiene esa columna, y el lector ve 0,06/0,04/0,05 justo debajo. Propuesta: agregar la columna a la tabla o redactar "(columna omitida; ver informe)".
- [CORREGIR] `pruebas.tex:186` (corrida de reentrenamiento 25-ago, "no promueve porque el error del LSTM empeora de 0,1155 a 0,1175") describe el criterio **anterior**. Desde el 2026-10-08 el gate es de no-inferioridad sobre el benchmark DEV (AUC media del híbrido en primarios sin país ≥ vigente − 0,02 y FPR ≥ alto ≤ vigente + 0,01; `docs/general/` y `CLAUDE.md`, "Estado final de los modelos"). Dejar el hecho histórico, pero rotularlo "criterio inicial, reemplazado".
- [AGREGAR] Pendiente conocido: la migración `010_metricas_modelo_gate_benchmark.sql` no está corrida (la escritura de `metricas_modelo` falla en modo best-effort) y la promoción con un modelo realmente nuevo nunca se ejercitó. Si la tesis afirma que RF-21 está "verificado", añadir ese matiz (la demostración fue vigente vs. vigente y vs. `artifacts_v2`).
- [OK] Limitaciones declaradas (`pruebas.tex:641-647`): sintéticos, cierre de día sin agregado parcial ni baseline personal, FPR por cambio de ubicación no medido, brecha de dominio. Coherente con `informe_final_modelos.md` §8.
- [ACLARAR] `pruebas.tex:440` dice "umbrales de producción" mientras `l.643` reconoce que el benchmark no replica el agregado parcial ni el baseline personal. Aclarar en una frase que "de producción" se refiere a los umbrales 40/70/90 y al decay, no al pipeline completo.
- [AGREGAR] Existe `docs/analysis/sesion_metricas_clasificacion_20261016.md` (rama `analysis/metricas-clasificacion`): matrices de confusión, precisión, F1 y exactitud para DEV, con tablas `.tex` listas en `scripts/analysis/metricas/salida/`. La tesis no reporta precisión/F1 del sistema y su fila "Evaluación" ofrece solo ROC-AUC/recall/FPR. Si se incorporan, rotularlas "sobre prevalencia artificial del benchmark (≈31 %)" porque precisión y F1 dependen de ella.

## 5. AWS en el capítulo de métricas (sección 10)

La tesis no contiene mediciones sobre AWS; el repo sí.

| Dato | Tesis | Repo (fuente) |
|---|---|---|
| Latencia `POST /eventos` p95 | 14,9 ms con Redis en memoria, sin Postgres (`pruebas.tex:200-232`, `conclusiones.tex:72`, `requerimientos.tex:232`) | Local → Upstash + Supabase: p50 921 ms, **p95 1197 ms**, p99 1467 ms, máx 5102 ms. Cliente (Argentina) → EC2 us-east-2 por HTTPS: p50 2945 ms, **p95 3047 ms**, p99 3119 ms, máx 4374 ms (n=300, 20 de calentamiento; `docs/verificacion/revision_requerimientos_v7_5_20261015.md:174-181`) |
| Probar conexión Keycloak desde la API en AWS | — | 987 ms (mismo documento, §4.2) |
| Despliegue | `arquitectura.tex:74-102`, `producto.tex:133-135,162` (t3.medium, Caddy+TLS, us-east-2, IMDSv2, SSM, sin SSH) | `infra/README.md`, `infra/variables.tf`: coincide. `t3.small` → `t3.medium` el 2026-10-15; Keycloak 26.8.1 en la misma instancia; Redis (Upstash) y Postgres (Supabase) externos |
| Memoria en EC2 | — | ~1,1 GB de 3,8 GB con TensorFlow + Keycloak (`infra/README.md:242`) |
| Arranque en frío | — | `/health/ready` puede dar 502 mientras carga TF (`docs/infra/plan_b_sesion2.md:89-90`) |
| Costos | — | Solo estimación a precio de lista, para `t3.small` (~USD 6/mes apagada + 0,0208/h): `infra/README.md:247-262`. **No hay estimación para `t3.medium`** |
| Disponibilidad | — | No medida: la instancia se apaga fuera de pruebas y demos por diseño |
| Seguridad verificada | `producto.tex:133` | TLS válido 6-oct → 4-ene-2027, `/docs` 404, 8001 cerrado, 403 ante uid ajeno, breaker abierto tras 3×401 (`docs/infra/plan_b_sesion2.md:48-75`, `revision_requerimientos…:5`) |

Discrepancias:
1. [CORREGIR/AGREGAR] `conclusiones.tex:72` y `requerimientos.tex:232` presentan p95 = 14,9 ms como el resultado de RNF-01 sin salvedad de topología. El propio repo concluye que "el 'casi tiempo real' del RNF-01 vale para el cómputo del scoring, no para el extremo a extremo con esta topología" (`revision_requerimientos…:181`). Propuesta de redacción: "El cómputo del scoring tarda 14,9 ms (p95) en un entorno aislado; el extremo a extremo con Redis y PostgreSQL gestionados es de 1,2 s (p95) desde la misma región de red local y de 3,0 s desde un cliente en Argentina hacia una instancia en us-east-2, dominado por viajes de red fijos."
2. [ACLARAR] La meta RNF-01 (p95 ≤ 500 ms) **no se cumple** extremo a extremo (1197 ms y 3047 ms). Hay que decidir si la meta se redefine por capa (cómputo vs. extremo a extremo) o se declara incumplida. Hoy la tabla `tab:metas-modelo` (`pruebas.tex:288`) la marca "Sí".
3. [AGREGAR] `pruebas.tex:639` solo advierte "Redis simulado y sin concurrencia"; añadir "la latencia API→Redis/Postgres dentro de AWS no se separó".
4. [AGREGAR] Latencia ya explicada: `localhost` vs `127.0.0.1` (2067 ms → 16,7 ms, `pruebas.tex:592`). Para evitar que se confunda con los 3 s de AWS, aclarar que la coincidencia numérica (~3,1 s en `ensayo_pool_hash_chain_20260909.md`) es otro fenómeno (resolución de `localhost` en la máquina de desarrollo).
5. [ACLARAR] La versión desplegada en EC2 (`c8c52f2`) es anterior al cierre de modelos (`docs/e75/x2b_origen_cifras.md:164`); no está verificado qué artefactos sirve. Si la tesis afirma que la demo en AWS usa los modelos finales, hay que verificarlo o matizarlo.
6. [AGREGAR] Faltan, y conviene declararlos como "no medido": throughput/concurrencia en AWS, CPU/memoria de la API sola en `t3.medium`, backups y monitoreo (no existen; el state de Terraform es local, `infra/README.md:272-285`).
7. `docs/e75/x4_cifras.md:5` afirma "nada corrió contra AWS, Redis ni Postgres reales" para cierto lote de cifras. No contradice lo anterior (esas son otras cifras), pero hay que citar cada medición con su entorno.

## 6. Otros puntos de `pruebas.tex`

- `pruebas.tex:188` (concurrencia: 50 escrituras concurrentes a Postgres, 0 errores, trigger +0,042 ms/INSERT) [OK] vs `docs/general/ensayo_pool_hash_chain_20260909.md`. [ACLARAR] fue en Postgres/Redis descartables locales, no Supabase.
- `pruebas.tex:200-232` (RNF-01) [OK] frente al ensayo, pero el 880 ms de máximo y el p99 de 148,9 ms se atribuyen al LSTM "por inferencia" (l.233) y no está instrumentado: dejar así.
- `pruebas.tex:582` (umbral de aprendizaje 20) coincide con `config_store.UMBRAL_APRENDIZAJE_DEFAULT = 20`. [OK]
- Auth: `CLAUDE.md` documenta tokens de sesión con TTL de 8 h y key por agente con `--uid` obligatorio; confirmar que `requerimientos.tex` (RNF-03) no describa todavía el esquema previo (key global).

## 7. Resumen de acciones sugeridas (ordenadas por impacto)

1. Re-ejecutar suites + cobertura y actualizar 353→397, 530→574, % de cobertura y las tablas de ejecución.
2. Añadir bloque AWS al cap. 10: latencia 1197 ms / 3047 ms, y rotular 14,9 ms como cómputo en entorno aislado; decidir qué se hace con la meta de RNF-01.
3. Reclasificar RNF-11 como parcial en `pruebas.tex:166`.
4. Marcar el criterio de promoción de `pruebas.tex:186` como histórico y describir el gate actual; declarar la migración 010 y la promoción real como pendientes.
5. Agregar la columna "sin decaimiento" a `tab:bench-fpr` o aclarar `l.491`.
6. Incorporar tabla CU/HU → pruebas.
7. Opcional: incluir precisión/F1 con la advertencia de prevalencia (ver documento de métricas alternativas).
