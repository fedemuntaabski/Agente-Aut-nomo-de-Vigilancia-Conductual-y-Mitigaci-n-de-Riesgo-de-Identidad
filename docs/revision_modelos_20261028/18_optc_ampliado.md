# F4: OpTC ampliado (2026-10-28) — preparado, comparación en espera de datos

Protocolo: `11_protocolo.md` §4 (commit `351691c`). Inventario: `21_inventario_datos.md`.

## 1. Lo hecho

- **Extracción** de los 17 archivos/miembros descargados con `scripts/optc/extraer_ecar_detalle.py`, por archivo y en streaming, 3 en paralelo (`scripts/optc/extraer_ampliado.sh`), a `data/sandbox/20261028/optc/*.parquet` (gitignorado). 14 minutos en total [V, `optc/progreso.log`].
- **Cobertura** [V, `f0/cobertura_optc.json`]: 125 hosts (AIA-51-75, 201-225, 351-375, 401-425 y 651-675), continuos del **24/09 09:59 al 25/09 14:38** (hora local, UTC−4). Ningún evento del 23/09 ni de los días benignos 17-22/09.
- **Ground truth** en `scripts/optc/ground_truth_optc.csv`: 39 ventanas (host, día, inicio, fin, certeza `exacta`/`aproximada`/`incierta`, página y línea de inicio/fin en `data/OpTCRedTeamGroundTruth.pdf`, descripción). Las líneas se cuentan sobre `pdftotext -layout` de cada página. Criterios:
  - inicio = primera acción del red team en el host; fin = cierre/kill/pérdida de contacto, o última acción registrada;
  - las reinfecciones nocturnas del Día 2 (0010, 0069, 0203, 0358, 0618, 0851, DC1, 24/09 15:42 → 25/09 09:00) y la persistencia WMI de 0501 el 25/09 quedan como `incierta`: el PDF dice que el agente "corrió" pero no registra acciones;
  - el fin de DC1 del Día 1 es `aproximada` (el kill de los 14 hosts, 15:24:33; el resumen dice "Killed all agents").

## 2. Por qué no se compara todavía

El split fijado en el protocolo es: entrenamiento con benignos ≤ 22/09, **DEV = Día 1 (23/09)**, HOLDOUT = Días 2-3 (24-25/09), una sola pasada. Con lo descargado:
- No hay Día 1 → no hay DEV en estos rangos.
- No hay benignos → ISO-host y los perfiles en línea no tienen historia de los hosts nuevos.
- Lo que sí hay (24-25/09) es justamente el **HOLDOUT**. Usarlo ahora para explorar lo contaminaría, así que no se mira.

Hosts con ataque en lo descargado (solo HOLDOUT): Día 2, reinfección nocturna incierta en 0069 (51-75), 0203 (201-225) y 0358 (351-375); Día 3, exacta en 0051 (51-75) y 0351 (351-375); y 0501 (ya en 501-525). Los hosts del Día 1 de estos rangos (0201, 0205, 0355, 0402, 0419, 0660) aparecen el 24-25/09 sin ataque: serán negativos del HOLDOUT.

## 3. Qué falta para correr F4

Bajar lo que lista `21_inventario_datos.md` ("Lo que falta descargar"): el **23/09** y los **benignos 17-22/09** de AIA-201-225, 351-375, 401-425, 51-75 y 651-675. Con eso, el script de F4 (pendiente, mismo patrón que `evaluar_lanl.py`) corre la comparación en DEV y la pasada única de HOLDOUT, y se decide "un modelo con dos calibraciones" contra "dos modelos" (criterio fijado en `11_protocolo.md` §4).

## 4. Decisión provisional sobre un modelo o dos

Sin OpTC DEV no se decide con datos de host Windows. La evidencia de otro dominio está en LANL (`18b_lanl.md`): mismo Markov en línea y el mismo esquema de OR con cuantil móvil sobre autenticaciones, sin tocar el código del modelo, solo el vocabulario de símbolos y la referencia.

## 5. Segundo `/goal` (G4, 2026-10-28)

Inventario (`27_inventario_goal2.md`): `data/Dataset/optc_ampliado/` tiene los mismos 16 archivos ya extraídos en el primer `/goal` (SHA-256 en `data/sandbox/20261028b/inventario_optc_sha256.txt`), que cubren solo 24-25/09 (HOLDOUT). **El 23/09 (DEV) y los benignos 17-22/09 siguen sin descargar**, así que G4 no se puede correr: no hay DEV donde elegir, y el HOLDOUT de OpTC (una sola pasada) no se toca hasta tener una variante elegida en DEV. Sin cambios en la decisión provisional de §4.
