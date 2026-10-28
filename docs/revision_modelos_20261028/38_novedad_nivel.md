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

## 3. Medición (pendiente)
- **CLUE DEV**: los eventos `public_share_accessed` de CLUE no traen `ip_remota` (muestra de las primeras 200.000 líneas de `clue.json`: `params` = `token`, `uidOwner`, `itemSource`, `itemType`, `fileTarget`, `errorCode`) [V en la muestra, I para el resto]. Con este diseño el flag **no puede cambiar ningún nivel en CLUE**: FPR adicional 0 por construcción. Si se quisiera usar `uidOwner` o `token` como "destino" sería otro detector (cambio de diseño, decide el autor).
- **LANL 2015 (DEV, solo referencia)**: falta reproducir offline la regla exacta (destinos nuevos del día > cuantil móvil poblacional) sobre `data/sandbox/20261028/lanl/` (auth del split T/U DEV). La señal relacionada, rareza de destino con umbral móvil, da recall 0,44 con especificidad 0,954 en HOLDOUT (`36_` §3).
- **LANL 2017 31-90**: espera a H2 (descarga en curso).
