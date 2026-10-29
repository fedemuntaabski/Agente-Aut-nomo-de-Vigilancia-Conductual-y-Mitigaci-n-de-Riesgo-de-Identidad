# H3. Novedad de destino en el nivel, detrás de flag (tercer `/goal`)

Estado: **implementado y testeado; medición pendiente** (ver §3). No se propone como default: cambia política (regla 9, decide el autor).

## 1. Diseño
- Flag: `SCORING_DETECTOR_NOVEDAD=nivel`. Incluye todo lo de `=1` (entrada "primer acceso a …" en `explicacion`) y además:
- Un evento que es **primer acceso a un destino de red** (`public_share_accessed` con `params.ip_remota`, ventana 90 días, ≥ 3 días de historia) **y** cuyo usuario lleva hoy más destinos nuevos que el **cuantil móvil poblacional** (1 − 0,05) de "destinos nuevos por usuario-día" de los 30 días previos cuenta como anomalía para la regla de piso: el nivel queda ≥ `alto` (el `regla_piso.nivel_minimo` de la config). El score no cambia; `motivo` lo dice.
- Desempate: `>` estricto (empate no alerta, `11c_`). Cold start (menos de 50 usuario-días en la ventana): no escala.
- Estado: lista Redis `scoring:umbral_movil:novedad_destino` (`[fecha, n]` por usuario-día cerrado con historia, mismo mecanismo que el umbral móvil, prefijo ya excluido de `list_uids`), escrita **fuera** de `_mutate` y best-effort. Parámetros por env sin evidencia empírica propia: `SCORING_NOVEDAD_NIVEL_FPR` (0,05), `_VENTANA` (30), `_MIN` (50).
- Código: `novedad_service.novedad_al_nivel`, `umbral_destinos`, `registrar_destinos`; `ResultadoNovedad.destinos_nuevos_hoy`/`dia_cerrado`; `umbral_movil_service.cuantil` (helper extraído, `umbral()` igual que antes); `hybrid_service._mutate` (el bloque de novedad pasó antes de `assign_nivel_con_piso`, sin cambiar su efecto con `=1`).
- Contrato del evento sin cambios; PEP/PDP intacta (todo en la API).

## 2. Tests [V]
`api/tests/test_novedad_service.py`: modos del flag; conteo de destinos y cierre de día; cuantil y cold start; end-to-end con artefactos reales: con cold start `=nivel` da exactamente lo mismo que `=1`, y con la lista sembrada en ceros el último evento (destino nuevo) sube a ≥ alto sin cambiar el score ni los eventos anteriores. Flag apagado: tests existentes ("servicio no se llama", idéntico). Suite API: **526 passed, 4 skipped**.

## 3. Medición (LANL 2017 pendiente)
- **CLUE DEV**: los eventos `public_share_accessed` de CLUE no traen `ip_remota` (muestra de las primeras 200.000 líneas de `clue.json`: `params` = `token`, `uidOwner`, `itemSource`, `itemType`, `fileTarget`, `errorCode`) [V en la muestra, I para el resto]. Con este diseño el flag **no puede cambiar ningún nivel en CLUE**: FPR adicional 0 por construcción. Si se quisiera usar `uidOwner` o `token` como "destino" sería otro detector (cambio de diseño, decide el autor).
- **LANL 2015 (DEV, solo referencia)** [V]: la regla exacta de la API (destinos nuevos del usuario-día > cuantil 0,95 poblacional de los 30 días previos, ≥ 50 muestras, `>` estricto) reproducida offline con `scripts/lanl/clasificacion_lanl.py novedad_nivel <split>` sobre `dias.parquet` (n = rareza·D/(D+1), con selftest). Salida: `data/sandbox/20261028c/h3_novedad_nivel_lanl_dev.txt`. Es la misma señal de `18b_` pasada por la regla de la API, no un modelo nuevo; DEV ya se había mirado, así que es referencia, no confirmación.

| Split DEV | Usuario-días con umbral | Positivos (prevalencia) | TP | FP | FN | TN | Recall | Precision | Especificidad | FPR observada | Alertas/día |
|---|---|---|---|---|---|---|---|---|---|---|---|
| U_DEV (usuarios) | 257.099 | 83 (0,032 %) | 33 | 5.573 | 50 | 251.443 | 0,398 [0,288; 0,500] | 0,0059 [0,0032; 0,0093] | 0,978 | 2,17 % | 104 |
| T_DEV (días 4-28) | 206.219 | 155 (0,075 %) | 64 | 5.587 | 91 | 200.477 | 0,413 [0,328; 0,490] | 0,0113 [0,0073; 0,0155] | 0,973 | 2,71 % | 236 |

Lectura: por los empates del conteo entero y el `>` estricto, la FPR real queda en 2-3 % aunque se pida 5 %; con eso la recall (~0,40) es parecida a la de la rareza continua con 5 % (0,44 en HOLDOUT, `36_` §3) y la precision es el doble. Sigue siendo 🔴 en precision (1 ataque cada ~170 alertas en U_DEV). Lo que suma el nivel es que la alerta deja de ser solo informativa.
- **LANL 2017 31-90**: espera a H2 (descarga en curso).

## LANL 2017 días 31-90 (pasada única, 29/10) [V]
Misma regla (destinos nuevos del usuario-día > cuantil 0,95 poblacional de los 30 días previos, ≥ 50 muestras), sobre `nov_destino` de `evaluar_lanl2017.py completo()` (`data/sandbox/20261029/h2/completo.json`, `37_`): **FPR 2,18 %** en evaluación (472.534 usuario-días; DEV 2,40 %), 172 alertas/día. Sin red team en LANL 2017: no hay recall. En CLUE no puede actuar (sin `ip_remota`).

**Recomendación (no aplicada, decide el autor)**: la regla es estable entre DEV y evaluación y queda bajo el 5 % pedido en los dos datasets de host (LANL 2015 DEV 2,2 %, LANL 2017 2,2 %), con recall real 0,40 en LANL 2015. Prenderla (`SCORING_DETECTOR_NOVEDAD=nivel`) sumaría ~2 % de usuario-días en `alto` en telemetría de host; en CLUE no cambia nada. Razonable de prender para el agente de host, junto con un tope de alertas por analista.
