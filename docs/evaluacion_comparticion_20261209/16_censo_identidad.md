# 16. Censo dirigido de operaciones de identidad y permisos (ronda 5, para la analista)

Plan: `G:\pfi\plan_goal_precision_identidad.md`, fase 1. **Preregistro commiteado antes de armar la muestra**, junto con `scripts/revision/r5_muestra.py`. El análisis (`r5_analisis.py`) se commitea y se prueba con una planilla de juguete antes de que vuelva la real. Nada de esto cambia el default.

## Paso 1: verificación del cruce (hecha antes del preregistro)

El análisis del 08/12 contaba 286 días con `login_failed` y 0 etiquetados, y eso no parecía plausible. Verificado con `eventos_dev.parquet`, `mapa_uid.csv`, las claves de R1–R4 y `scores_impl_3d.parquet`:

- El cruce está bien: 63 `uid` en los eventos, los 63 en el mapa y en el universo puntuado; las 2.190 etiquetas de R1–R4 caen todas dentro del universo; la fecha es el día UTC (texto `YYYY-MM-DD`) en todos los archivos.
- **Lo que explica el 0**: el universo etiquetado (6.132 días) es la ventana puntuada de DEV, del **2021-08-03 al 2022-09-29** (después del corte temporal `2021-08-02`). Los eventos de `eventos_dev.parquet` empiezan en 2017-07-07: incluyen la historia previa al corte de los mismos usuarios, que es el período de entrenamiento del IF. Los 286 días con `login_failed` van de 2019-04-01 a 2021-06-24 y los 51 con `permission_changed` de 2017-07-10 a 2019-03-26: **todos antes del corte**, donde nunca hubo rondas.
- Operaciones de identidad (`email_changed`, `user_deleted`, `user_added_to_group`, `user_removed_from_group`): 9 días, de los cuales **uno solo** cae en la ventana puntuada (2022-01-18, el positivo de R4, U54, `email_changed`).

Corrección del conteo preliminar: no son "63 días DEV casi sin etiquetar", sino **~60 días de usuarios DEV anteriores al corte, más uno dentro de la ventana que ya está etiquetado**. No había un error de código en el cruce sino de población.

## Población (censo completo)

Los días-usuario (día UTC) de los **63 usuarios DEV** (los 60 de HOLDOUT no entran), de cualquier fecha (antes o después del corte), **sin etiquetar en R1–R4**, con al menos un evento `email_changed`, `user_deleted`, `user_added_to_group`, `user_removed_from_group` o `permission_changed`. Censo sin muestreo, peso 1. Si pasaran de 150 (no se espera), se toman todos los de identidad y un aleatorio de `permission_changed` hasta 150, con peso `tamaño/cupo`.

Lectura de "días-usuario de DEV" que se usa: días de los usuarios DEV, como en la partición del proyecto (`estado_modelos.md`: "usuarios DEV (63) y HOLDOUT (60)"). La ventana puntuada sola daría una población vacía. **Desvío declarado**: casi todos estos días son del período de entrenamiento del IF, así que el default no tiene score de producción para ellos.

Una sola entrega, ciega (sin scores, sin niveles, sin estrato): `casos.csv` con ids `I001…`, `mapa_uid.csv`, y `clave_r5.csv` sellada con su sha256 en `data/sandbox/20261209/r5/`. Las fichas salen de `scripts/etiquetado/fichas.py` (que rechaza `PROHIBIDAS`) y el paquete de `scripts/revision/f_paquete_ciego.py --ronda 5`, en `G:\Analista\Etiquetado_ronda5\`.

## Qué se va a medir cuando vuelva (`r5_analisis.py`)

1. **Positivos y precision del censo** (`merece_revision` / casos válidos, con Wilson): es la precision de una regla "operación de identidad o permisos". Se informa también por separado para identidad (4 tipos) y para `permission_changed`.
2. **Cuántos alerta hoy el default** en esta categoría (recall del default): solo se puede medir en la ventana puntuada. Ahí hay un solo día con operación de identidad (el positivo de R4, nivel medio: **0 de 1** alertado), y ningún día del censo cae en ella. Para los días anteriores al corte, el recall del default **no es medible**: son días de entrenamiento del IF y puntuarlos sería dentro de muestra. Se declara así, sin puntuarlos.
3. **Score de los positivos**: por lo mismo, solo se informa para los días de la ventana puntuada (el de R4: `hibrido_decay` 41,7).

## Control de calidad (sobre la planilla y las fichas, sin la clave)

Los mismos Q1–Q4 de `r4_analisis.py`, con Q3 en su **lectura estricta**:

| id | qué | criterio |
|---|---|---|
| Q1 | fidelidad: los conteos de ldap ("ldap (N)" o "ldap N") o de eventos ("(N eventos)") de los comentarios coinciden con la ficha | ≥ 95 % entre los comentarios con un conteo legible (si no hay ninguno, no aplica) |
| Q2 | compartición: en los casos con `compartir` > 0 en la ficha, el comentario lo menciona (link, compart, públic, share, permis) | ≥ 80 % |
| Q3 | operaciones sensibles: en los casos con **cualquier** operación de "Operaciones sensibles" distinta de `admin_settings_changed` (incluye `file_renamed` y todo `file_deleted`), el comentario menciona alguna | ≥ 80 % |
| Q4 | formato: los mismos `caso_id` que `casos.csv`, usuario y fecha coinciden, veredictos del vocabulario, sin vacíos | todos |

Si falla alguno, la ronda 5 se informa igual pero **la decisión de abajo queda en suspenso** (opción conservadora) hasta que el autor confirme la planilla.

## Decisión fijada de antemano

- **Si hay ≥ 3 positivos y la precision del censo es ≥ 0,20**: el próximo goal diseña una regla de identidad detrás de un flag (preregistrada, con su propio criterio de FP en la ventana puntuada).
- **Si no**: la línea se cierra y se documenta como límite en `limitaciones.md`.

Advertencias: (a) la precision se mide en días anteriores al corte (2017–2021) y la regla correría en datos nuevos; (b) el protocolo de etiquetado marca `permisos_admin` como categoría, así que una regla de identidad medida con sus etiquetas tiene la misma circularidad parcial que la compartición; (c) con ~60 casos, una precision de 0,20 tiene un IC de Wilson de ±0,1.


---

## Muestra y paquete (09/12, después del preregistro)

- `python scripts/revision/r5_muestra.py --out data/sandbox/20261209/r5`: 62 días con alguna de las cinco operaciones; 1 ya etiquetado (2022-01-18, el positivo de R4); **61 casos** en el censo (8 con operación de identidad, 53 solo con `permission_changed`), de **10 usuarios**, **todos anteriores al corte** (ninguno en la ventana puntuada). Peso 1 (no se llegó al tope de 150). Clave sellada: `clave_r5.csv`, sha256 `1975e00c…`.
- `fichas.py`: 61 fichas, sin palabras prohibidas. Las operaciones aparecen en "Operaciones sensibles", con su historia previa (por ejemplo, "`email_changed` user=U59 … En su historia previa: 0 / 0").
- `f_paquete_ciego.py --ronda 5 --entrega 1` → **`G:\Analista\Etiquetado_ronda5\entrega_1\`** + `entrega_1.zip` (214 KB) + `LEEME_PRIMERO.md` (explica que todos los casos tienen una operación de identidad o permisos y pide nombrarla en el comentario).
- `f_prueba_html.cjs`: carga (0 de 61), aviso de incompleto, criterios (3 tablas), filtro de pendientes (59), exportación y reimportación en una página limpia (3 casos): **pasa**.

## Análisis listo (`scripts/revision/r5_analisis.py`), probado con una planilla de juguete

`congelar` (Q4, copia y sha, sin la clave) → `control` (Q1–Q3 contra las fichas) → `analizar` (exige el control previo, verifica los dos sha, abre la clave, mide y aplica la decisión preregistrada). `scripts/revision/r5_prueba_juguete.py` arma una copia con las fichas reales y una clave y una planilla de juguete (no la clave real) y verifica 10 cosas: Q4 detiene un id de más; Q4 pasa con la planilla correcta; `analizar` no corre sin control; Q1 detecta un conteo equivocado; Q3 da la tasa esperada y no pasa; cuenta los positivos; la decisión queda en suspenso si el control falla; con un control que pasa aplica la regla (4/61 → se cierra); detecta la planilla modificada después de congelar. **10 de 10.**

Corrección declarada (antes de recibir la planilla real, detectada por la prueba de juguete): la lista de palabras de Q3 heredada de `r4_analisis.py` incluía "usuario" y "admin". Casi todo comentario dice "el usuario…", así que Q3 pasaba aunque el comentario no nombrara ninguna operación. En R5 se sacan esas dos palabras (lectura más estricta). R4 no se re-analiza: su decisión ya fue la conservadora.

Cuando vuelva la planilla: `r5_analisis.py congelar --planilla G:/Analista/Etiquetado_ronda5/planilla_ronda5_entrega_1.csv` → `control` → `analizar`. **Este goal no la espera.**
