# G1: detector de novedad por usuario (2026-10-28)

Protocolo: `11b_protocolo_goal2.md` §G1 (commiteado antes de medir). Cifras [V] salvo marca.

## 1. Medición en LANL 2015 (DEV únicamente; el HOLDOUT de LANL ya se usó)

- **Datos**: `proc.txt.gz` (2,36 GB, 426.045.096 líneas) en streaming con el extractor nuevo `scripts/lanl/extraer_proc.py` (16 min, mismo filtro de cuentas humanas que `extraer_auth.py`, solo `Start`) → 4.206.114 tuplas (usuario, día, proceso) en `data/sandbox/20261028b/g1/proc.parquet`. Evaluación: `scripts/lanl/novedad_proc.py` → `data/sandbox/20261028b/g1/novedad_proc_T_DEV.json`.
- **Score**: procesos iniciados en el día que el usuario nunca había iniciado (mínimo 3 días previos activos en proc). Variante fracción = nuevos / distintos del día. Combinación = máximo de percentiles con la rareza de destino de `18b_`.
- **Conjunto**: split T DEV (días 4-28), usuario-días con los cinco scores: 98.195 filas, 7.481 usuarios, **122 positivos de 72 usuarios atacados** (cobertura 122/155 = 79 % de los positivos de T DEV con rareza; supera el 50 % del protocolo, la lectura es concluyente). IC 95 % bootstrap por usuario, 1.000 réplicas.

| detector | ROC-AUC [IC] | PR-AUC | recall FPR 1 % | recall FPR 5 % |
|---|---|---|---|---|
| ISO autenticación (por tasa) | 0,819 [0,769–0,865] | 0,007 | 0,115 | 0,295 |
| Markov (PC destino × logon) | 0,422 [0,348–0,499] | 0,001 | 0,000 | 0,000 |
| **rareza de destino** | 0,785 [0,732–0,833] | **0,069** | **0,328** | **0,475** |
| novedad de proceso (cantidad) | 0,702 [0,636–0,762] | 0,005 | 0,090 | 0,246 |
| novedad de proceso (fracción) | 0,660 [0,599–0,715] | 0,002 | 0,008 | 0,107 |
| máx(rareza, novedad de proceso) | 0,803 [0,751–0,847] | 0,040 | 0,254 | 0,451 |
| máx(rareza, fracción) | 0,794 [0,743–0,838] | 0,064 | 0,205 | 0,385 |

**Criterio ("aporta" si el IC de combinación − rareza en AUC no incluye 0 por arriba)**: combinación − rareza = **+0,017 [−0,013; 0,051]** (cantidad) y +0,009 [−0,021; 0,039] (fracción). **No aporta.** A FPR fija la combinación **pierde** recall frente a la rareza sola (0,25 contra 0,33 al 1 %): el presupuesto que se lleva la novedad de proceso se resta a la señal buena.

**Lectura.** En LANL el ataque es movimiento lateral con credenciales robadas: lo que cambia es **a qué equipos** se autentica la cuenta, no **qué programas** corre (los procesos de LANL están anonimizados como `P<n>` y los del atacante en el equipo destino se registran con otra cuenta o no aparecen). La novedad sirve cuando el recurso nuevo es el canal del ataque. Para el agente, los análogos directos son destino de red nuevo y herramienta de exfiltración nueva [I]; la evidencia de proceso de LANL no se transfiere sin más (P-23 sigue en pie como diseño, no como evidencia de proceso).

Validación externa pendiente: LANL 2017 (no está en disco) u OpTC DEV (el 23/09 no está descargado) (`27_inventario_goal2.md`).

## 2. En la API, detrás de `SCORING_DETECTOR_NOVEDAD=1`

| pieza | archivo | qué hace |
|---|---|---|
| servicio | `api/app/scoring/novedad_service.py` | recurso del evento desde `params` (sin cambiar el contrato): `destino:<ip_remota>` (`public_share_accessed`), `proceso:<process>` (`app_enabled`), `carpeta:<dir de file>` (`file_*`); ventana 90 días, mínimo 3 días previos con actividad; cuenta nuevos y fracción del día; ignora eventos backdated |
| estado | `UserScoringState.novedad` | dict JSON (`vistos`, `dias`, `fecha`, `nuevos`, `distintos`); `None` en blobs viejos y con el flag apagado |
| orquestación | `hybrid_service._mutate` | se llama solo con el flag, sin I/O; si el evento es un primer acceso, suma a `explicacion` la entrada `primer acceso a <clase>:<recurso>` (campo `z_score` = recursos nuevos del día, no es un z) |

**Informativo**: no cambia score, nivel, piso ni acción. Enchufarlo al nivel (por ejemplo como tercer término del máximo calibrado) cambia la política y la medición de §1 no lo justifica para proceso; para destino, la evidencia de `18b_` sí, pero en otro dominio. Decide el autor.

Explicabilidad: una línea por evento, "primer acceso a destino:203.0.113.7", que un analista entiende sin saber nada del modelo.

## 3. Verificación

- `api/tests/test_novedad_service.py` (9): recurso por clase y sin recurso; sin historia no reporta; primer acceso y repetición en el día; ventana; backdated; blob viejo y roundtrip; flag apagado por defecto; **flag apagado: el servicio no se llama, el estado queda `None` y las respuestas son idénticas**; flag prendido: explica "primer acceso a proceso:rclone.exe" con score, nivel y acción idénticos al flag apagado.
- Regresión y suite completa: ver `33_costo_flag.md` §3 y el cierre en `LIMITACIONES_Y_ESTADO.md` §7.
