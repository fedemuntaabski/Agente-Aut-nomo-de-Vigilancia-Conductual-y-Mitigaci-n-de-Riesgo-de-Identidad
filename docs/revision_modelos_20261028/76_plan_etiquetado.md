# Plan: etiquetado ciego de CLUE DEV por Claude, para confirmación de un analista

## Contexto

El sistema no tiene ninguna etiqueta propia: toda alerta en CLUE se cuenta como falso positivo y "menos alertas puede ser ceguera" (`73_` §3, `METRICAS_SISTEMA.md` §1.1). El protocolo `48b_protocolo_etiquetado.md` quedó preparado y nunca se ejecutó: pedía dos revisores humanos y una muestra por detector (ISO/LSTM/Markov) que ya no corresponde al default actual (ISO + novedad).

Este plan lo reemplaza: **Claude etiqueta a ciegas** una muestra de usuario-días reales y deja el material listo para que **un analista confirme o corrija**. Las etiquetas son juicio de triage ("¿merecía la atención de un analista?"), no prueba de ataque: en CLUE no hay dueño de cuenta para confirmar.

Decisiones del autor (11/11): datos = CLUE DEV post-corte; muestra ciega de ~400; el analista solo confirma (ve mi etiqueta y evidencia); entrega = CSV + fichas `.md` como fuente, más una página HTML generada desde ellos.

**Resultado esperado:** `etiquetas_claude.csv` congelado antes de abrir la clave, paquete para el analista, y un cruce provisional contra las alertas del default, marcado "sin confirmar".

## Contexto: leer antes de empezar

Con Read, completo y en orden:
1. `CLAUDE.md`, `docs/contexto/estado_modelos.md`, `docs/contexto/limitaciones.md`
2. `docs/revision_modelos_20261028/METRICAS_SISTEMA.md`, `LIMITACIONES_Y_ESTADO.md` §16, `73_veredicto_goal9.md`
3. `48b_protocolo_etiquetado.md`, `45_datos_etiquetados.md`, `19_revision_usuarios_clue.md`
4. Este plan (copiado a `76_plan_etiquetado.md`) y, si existe, `76c_estado_etiquetado.md`: retomar desde su próximo paso.

## Reglas duras

1. **Timer cada 20 min, primer acto** (`CronCreate`, `7,27,47 * * * *`): revisa fase, último push y lote en curso; línea en la bitácora. No se cancela hasta terminar el cierre.
2. **Ciego de verdad.** Mientras etiqueto no abro `clave.csv`, `scores_*.parquet`, `f2_*`, `alertas_exclusivas_r1.csv` ni nada con score, nivel o detector. La clave se abre solo después del commit que congela las etiquetas; su SHA-256 se anota antes.
3. **Criterios escritos antes de mirar casos** (`11j_`). Después del piloto se congelan con commit. Todo cambio posterior es una enmienda fechada, y los casos ya etiquetados no se reetiquetan salvo que la enmienda lo diga para todos.
4. **Etiquetas realistas, no convenientes.** No se ajusta ninguna etiqueta después de abrir la clave. No se usa ninguna etiqueta para cambiar modelo, umbrales ni parámetros en este `/goal`.
5. **Solo datos reales.** Solo CLUE DEV post-corte. No se abre HOLDOUT de CLUE, GUIDE_Test, LANL 2015 ni OpTC.
6. **Sin cifras de detección.** Lo que salga se llama "precisión de alertas frente al juicio de revisión" y "días sin alerta que merecían revisión". Nunca recall ni detección.
7. **Commit y push tras cada fase y cada 2 lotes**, rama `analysis/etiquetado-clue` (nueva, desde `demo/aws-video3`, que contiene `analysis/datos-reales`). Sin trailers ni menciones de Claude. Nunca `data/`, `.env` ni tokens.
8. **No se toca:** `api/`, `agent/`, `frontend/`, artefactos (`scripts/models/*`, `models/score_hibrido/*`), EC2, Supabase, `.env`, parámetros de negocio. Sin dependencias nuevas. Sin subagentes.
9. **Archivos `.md` durante el trabajo:** protocolo `11j_`, bitácora `76b_`, estado `76c_`, resultado `77_`.
10. **Al cierre:** `METRICAS_SISTEMA.md`, `LIMITACIONES_Y_ESTADO.md` §17, `01_decisiones.md`, `README.md` de la carpeta, `estado_modelos.md` y plan del siguiente.

## Diseño

### Unidad y universo
Usuario-día de `data/benchmark/ampliado/scores_g9_iso.parquet` (default vigente: 6.132 días, 63 usuarios, 2021-08-03 a 2022-09-29). "Alerta" = `nivel_decay` en alto o crítico: **163 días de 30 usuarios** (58 solo por novedad). Verificar al inicio que reproduce 2,66 %.

### Muestra (~400), con probabilidades conocidas
- **Todos los 163 días con alerta.**
- **240 días sin alerta**, al azar con semilla fija, 60 por estrato: {usuario con alguna alerta, usuario sin alertas} × {`nivel_decay` medio, bajo}. Si un estrato no llega a 60, se reparte el resto y se anota.
- Peso de cada caso = N del estrato / n muestreado, guardado en la clave: permite estimar sobre los 5.969 días sin alerta.
- Los casos se mezclan y reciben `caso_id` aleatorio (`C001`…).

### Cegado
- Lo que veo: `caso_id`, usuario enmascarado (`U01`…`U63`, mapeo en la clave), fecha, ficha. Nada de score, nivel, detector, estrato ni peso.
- **Fuga declarada:** en la exploración de este plan vi el conteo de alertas de 8 usuarios (uno concentra 56) y 3 filas viejas de `alertas_exclusivas_r1.csv`. Por eso se enmascaran los uid y el estrato "usuario con alertas" incluye días sin alerta de esos mismos usuarios: el usuario no delata si el día fue alerta.
- **Circularidad declarada:** volumen, horario y recurso nuevo son lo que mira el modelo. Para no copiarlo, el criterio se apoya primero en lo que el modelo no ve: tipo de operación (borrado, compartir, permisos, administración, fallos de login), amplitud y semántica de rutas, ritmo (humano o cliente automático) y secuencia.

### Ficha por caso (`fichas/C###.md`, ~80 líneas)
Generada desde `data/processed/clean_valid_*.parquet` (tienen `type`, `time`, `uid`, `role`, `location_country`, `params_json`), horas en Europe/Vienna:
- **Día:** eventos por tipo, histograma por hora, primer y último evento, rutas y carpetas raíz distintas, rutas y carpetas **nunca vistas** en toda la historia previa del usuario, ritmo (máximo de eventos por minuto, mediana entre eventos), logins (intentos, éxitos, fallos), país, rol.
- **Eventos sensibles completos:** compartir, links públicos, permisos, borrados, papelera, altas y bajas de usuarios y grupos.
- **Línea de tiempo comprimida:** rachas del mismo tipo y carpeta colapsadas.
- **Línea base propia:** 30 días activos previos y resumen de toda la historia (mediana y p90 de eventos, horas habituales, tipos habituales, carpetas habituales, días activos por semana).
- **Desvío:** tabla día contra línea base. **Vecindad:** una línea por cada uno de los 3 días activos anteriores y posteriores.

### Etiqueta (una fila por caso en `etiquetas_claude.csv`)
| campo | valores |
|---|---|
| `veredicto` | `merece_revision`, `no_merece`, `no_se_puede_saber` (igual que `48b_`) |
| `categoria` | principal y, si hay, secundaria: `descarga_masiva`, `borrado_masivo`, `comparticion_externa`, `permisos_admin`, `fallos_login`, `horario_atipico`, `recursos_nuevos`, `volumen_atipico`, `automatizacion`, `ninguna` |
| `severidad` | 1 a 3 (qué tan urgente sería) |
| `confianza` | 1 a 3 |
| `motivo` | una o dos líneas, en criollo |
| `evidencia` | cifras o eventos concretos de la ficha que sostienen el veredicto |

`11j_` fija reglas de decisión por categoría, qué hace falta para `merece_revision` (señal concreta respecto de la línea base propia, no solo "raro"), cuándo corresponde `no_se_puede_saber` (historia insuficiente, ficha ambigua) y casos ancla del piloto.

### Revisión del analista (solo confirmación)
`planilla_analista.csv` = mis columnas + `analista_confirma` (sí/no), `veredicto_analista`, `categoria_analista`, `comentario`, `analista`, `fecha`. El analista tampoco ve score ni nivel. `revision.html`: un solo archivo, sin servidor ni librerías, con los datos embebidos; lista filtrable, ficha en `<pre>`, botones confirma/corrige, progreso en `localStorage`, botón que exporta el mismo CSV. La fuente de verdad es el CSV.

## Archivos

Nuevos, en `scripts/etiquetado/`:
- `muestra.py`: universo → muestra, `casos.csv` (ciego) y `clave.csv` (oculta) + SHA-256. `--piloto 20` saca días **fuera** de la muestra.
- `fichas.py`: `casos.csv` → `fichas/*.md` y, con `--html`, `revision.html`. Lee con DuckDB como `scripts/extract_user_events.py`.
- `cruzar.py`: etiquetas + clave → cifras. Reusa `confusion()` y `tasas()` de `scripts/benchmark/clasificacion.py`. Columna `veredicto_final` = la del analista si existe, si no la mía: el mismo script sirve después de la confirmación.

Cada script lleva asserts de autochequeo (sin columnas de score en salidas ciegas, tamaños por estrato, pesos que suman 5.969, enums válidos).

Salidas: `data/sandbox/20261111/etiquetado/` (gitignorado: fichas, HTML, clave, zip para el analista). Versionado en `docs/revision_modelos_20261028/etiquetado/`: `etiquetas_claude.csv` y `planilla_analista.csv` (con uid enmascarado) y, tras el congelado, `clave.csv`.

## Fases

**F0. Arranque.** Timer; rama; copiar este plan a `76_plan_etiquetado.md`; `76b_`, `76c_`; SHA-256 de los 9 artefactos (`integridad_artefactos.py`).
**F1. Protocolo `11j_`** (criterios, enums, limitaciones declaradas), antes de ver ningún caso. Commit.
**F2. Scripts** `muestra.py` y `fichas.py`. Generar muestra y clave; anotar SHA-256 de la clave. Commit.
**F3. Piloto:** 20 días fuera de la muestra. Ajustar ficha y criterios, sumar casos ancla. **Congelar `11j_`** con commit.
**F4. Etiquetado:** 400 casos en lotes de 20, leyendo cada ficha entera. Al empezar cada lote, releer reglas y casos ancla. Guardar CSV al cerrar cada lote; commit cada 2 lotes; `76c_` con el último `caso_id`.
**F5. Consistencia propia:** 40 casos al azar reetiquetados sin ver la primera etiqueta. Kappa de Cohen conmigo mismo; se reporta, no se corrige nada.
**F6. Congelado:** commit de `etiquetas_claude.csv`; anotar hash del commit en `76b_`.
**F7. Abrir la clave y cruzar** (`cruzar.py`), provisional:
- precisión de alertas = `merece_revision / (merece_revision + no_merece)`, IC 95 % bootstrap **por usuario**, total y por origen (ISO / solo novedad);
- % de `no_se_puede_saber`, aparte;
- días sin alerta que merecían revisión, estimación ponderada con IC, por estrato;
- distribución de categorías en alertas y en no alertas;
- sensibilidad: mismas cifras sin el usuario más cargado y solo con confianza ≥ 2.
**F8. Paquete del analista:** `planilla_analista.csv`, fichas, `revision.html`, `LEEME_analista.md` (qué se le pide, criterios, tiempo estimado) y zip.
**F9. Cierre:** `77_etiquetado_resultado.md`, documentos de la regla 10, `78_plan_*` (qué hacer cuando vuelva la planilla confirmada), memoria, último push, recién ahí cancelar el timer.

## Limitaciones que se declaran en `77_`
- Juicio de triage sobre seudónimos, sin dueño de cuenta: no es verdad de ataque.
- Etiquetador único y es un LLM; hasta la confirmación del analista toda cifra es provisional. La confirmación viendo mi etiqueta tiene sesgo de anclaje (decisión del autor).
- Fuga y circularidad de arriba. Alertas concentradas en pocos usuarios: IC anchos.
- Solo día cerrado: no cubre la oscilación dentro del día.
- Dominio nube: nada se transfiere al agente de host.
- DEV ya se usó para elegir el default: sirve para describir, no para confirmar.

## Verificación
1. `muestra.py`: 163 alertas reproducen 2,66 %; asserts de estratos y pesos; `casos.csv` y fichas sin ninguna columna ni palabra de score o nivel (grep).
2. `fichas.py`: 3 fichas contrastadas a mano contra los eventos crudos del parquet (conteos por tipo y rutas nuevas).
3. `etiquetas_claude.csv`: 400 filas, enums válidos, `motivo` y `evidencia` no vacíos; commit de congelado anterior a la primera lectura de `clave.csv`.
4. `cruzar.py`: autochequeo con una tabla de juguete de resultado conocido (test del script, no medición) y `SUPABASE_DB_URL= python -m pytest api/tests/test_clasificacion_benchmark.py`.
5. `revision.html`: abrir en el navegador, confirmar un caso, corregir otro, exportar y comparar el CSV con la planilla.
6. SHA-256 de los 9 artefactos igual al inicio; `git status` sin cambios en `api/`, `agent/`, `frontend/`.

## Estimado
F0-F3 ~1 h 30; F4-F5 ~5-7 h (lo largo es leer 440 fichas); F6-F9 ~1 h 30.
