# F4b: LANL 2015, red team real (2026-10-28)

Protocolo: `11_protocolo.md` §3 (commit `351691c`, antes de medir). Scripts: `scripts/lanl/extraer_auth.py` y `scripts/lanl/evaluar_lanl.py` (`puntuar`, `evaluar`). Salidas en `data/sandbox/20261028/lanl/` (gitignorado). Datos: Kent, A. D. (2015), *Comprehensive, Multi-Source Cyber-Security Events*, LANL, doi:10.17021/1179829, licencia CC0 (`20_`). Cifras [V] salvo marca.

## 1. Datos y procesamiento

- **Extracción en streaming** de `auth.txt.gz` (7,1 GB comprimidos, 1.051.430.459 líneas): 50 min, un parquet por día con tuplas únicas por usuario-hora (`user, day, hour, src, dst, auth_type, logon_type, orient, ok, n, t_min`), 58 días, ~0,5 GB. Excluye cuentas de máquina (`*$`) y `ANONYMOUS LOGON`.
- **Puntuado** (`evaluar_lanl.py puntuar`): 11 min, pico de RAM 5,4 GB (`ram_puntuar.json`). Población: cuentas `U<n>` de cualquier dominio (se excluyen además `SYSTEM`, `LOCAL SERVICE`, `NETWORK SERVICE` y otras integradas). 596.172 usuario-días de 30.342 cuentas; 181 usuario-días positivos (104 usuarios del red team, todos `U<n>`).
- **Calentamiento** días 1-3 (ISO se ajusta con todos los usuario-días de esos días, sin etiquetas; contiene 6 usuario-días del red team, contaminación declarada).
- Implementación: en la secuencia del Markov, símbolos consecutivos iguales se colapsan (la extracción ya agrega por hora, así que repeticiones exactas no aportan orden).

## 2. Resultados en DEV

Conjunto: usuario-días con los tres scores (usuario con ≥ 3 días activos previos). IC 95 % bootstrap por usuario.

**Split T (el del plan): días 4-28**, 210.625 usuario-días, 155 positivos (prevalencia 0,074 %), 91 usuarios atacados (`resultados_T_DEV.json`):

| detector | ROC-AUC | PR-AUC | recall FPR 1 % | recall FPR 5 % |
|---|---|---|---|---|
| ISO autenticación (por tasa) | 0,787 [0,739–0,829] | 0,0027 | 0,077 | 0,200 |
| Markov en línea (PC destino × logon) | **0,470** [0,420–0,521] | 0,0006 | 0,000 | 0,000 |
| Rareza de PC destino | 0,765 [0,716–0,810] | **0,0266** (36 × prevalencia) | **0,329** | **0,452** |

**Split U (por usuario, días 4-58, mitad DEV)**: 259.273 usuario-días, 83 positivos (0,032 %), 46 usuarios atacados (`resultados_U_DEV.json`): ISO 0,747, Markov 0,589, rareza 0,749 con PR-AUC 0,036 (114 × prevalencia) y recall 0,33/0,41 con FPR 1 %/5 %.

**OR con umbral por cuantil móvil (7 días, presupuesto en tercios, sin etiquetas):**

| | FPR observada (objetivo 5 %) | recall | FPR observada (objetivo 1 %) | recall | mediana horas hasta la 1.ª alerta (5 %) | atacados nunca alertados (5 %) |
|---|---|---|---|---|---|---|
| T DEV | **4,63 %** [4,41–4,85] | 0,355 | **1,09 %** | 0,174 | 4,5 h | 4 de 90 |
| U DEV | **4,64 %** [4,38–4,93] | 0,325 | **1,05 %** | 0,157 | 16 h | 2 de 45 |

FPR semanal del OR (objetivo 5 %): 4,1-5,4 % salvo la primera semana (7,2-7,4 %, ventana todavía corta), dentro del criterio de `11_protocolo.md` §5.

**Lectura de DEV (criterios fijados en el protocolo):**
- **"Markov aporta": no.** Markov − ISO = −0,32 [−0,40; −0,23] (T) y −0,16 [−0,30; 0,03] (U). En este dominio el Markov por usuario no detecta el red team.
- **"El OR aporta": no.** Contra el mejor individual (rareza) con el mismo presupuesto: −0,065 [−0,146; 0,021] (T, 5 %) y −0,058 [−0,102; −0,015] (T, 1 %). El tercio del presupuesto que va al Markov se pierde.
- **El umbral por cuantil móvil sí funciona:** mantiene la FPR cerca del objetivo sin ninguna etiqueta (4,6 % para 5 %, 1,05-1,09 % para 1 %).
- La señal útil es la **rareza de destino** (credenciales usadas contra equipos nuevos para esa cuenta): misma AUC que ISO pero un orden de magnitud más precisión (PR-AUC) y el doble de recall a FPR fija.

**Diagnóstico exploratorio (DEV T, post hoc, no usado para elegir nada; `exploratorio_markov_T_DEV.json`):** los usuario-días atacados son de cuentas más activas (mediana de log eventos 6,92 contra 5,77); la LLR media por transición se diluye entre miles de autenticaciones propias de la cuenta (positivos −0,80, negativos −0,72) y está correlacionada con el volumen (r = 0,46). El máximo horario de la LLR tampoco ayuda (AUC 0,51). Un solo indicador de volumen, PC destino distintos en el día, da AUC 0,84: parte de la señal de LANL es "cuentas activas con más destinos", lo que también infla a ISO [I].

## 3. HOLDOUT (pasada única)

Una sola pasada por split, con los detectores y criterios del protocolo sin cambios, más la enmienda 1 (umbral móvil del split T con la línea de tiempo completa; commit `488e430`, antes de ver ningún resultado de HOLDOUT; con esa enmienda T DEV da idéntico). Candados `HOLDOUT_LANL_USADO_{U,T}_HOLDOUT.json`: U 13:44-13:59, sha256 de la salida `5eb13b21…602c9f`; T 13:58-14:14, `2ac1c69f…d1dc7a`.

**U HOLDOUT (confirmatorio):** 259.160 usuario-días, 77 positivos (prevalencia 0,030 %), 45 usuarios atacados (`resultados_U_HOLDOUT.json`):

| detector | ROC-AUC | PR-AUC | recall FPR 1 % | recall FPR 5 % |
|---|---|---|---|---|
| ISO autenticación | 0,807 [0,763–0,849] | 0,0011 | 0,078 | 0,169 |
| Markov en línea | 0,606 [0,538–0,669] | 0,0004 | 0,000 | 0,000 |
| Rareza de PC destino | 0,783 [0,717–0,847] | **0,0205** (69 × prevalencia) | **0,351** | **0,468** |

| OR con cuantil móvil | FPR observada | recall | atacados alertados | mediana horas a la 1.ª alerta |
|---|---|---|---|---|
| objetivo 5 % | **4,61 %** [4,35–4,89] | 0,377 [0,255–0,507] | 43 de 45 | 0 h (p75 50,5 h) |
| objetivo 1 % | **1,02 %** [0,89–1,14] | 0,182 | 38 de 45 | 30 h |

- **"Markov aporta" no se confirma; se confirma lo contrario:** Markov − ISO = −0,20 [−0,30; −0,11].
- **"El OR aporta" no se confirma:** OR − rareza = −0,065 [−0,163; 0,043] (5 %) y −0,052 [−0,114; 0,013] (1 %).
- Rareza − ISO en AUC: −0,025 [−0,098; 0,049] (empate); en recall con FPR fija la rareza casi triplica a ISO.

**T HOLDOUT (días 29-58, descriptivo):** 5 positivos de 4 usuarios en 307.808 usuario-días. Con n = 5 los IC de AUC van de 0,40 a 0,91: no se lee nada sobre detección. Sí sirve para FPR (`23_validacion_umbral_movil.md`): 4,64 % y 0,99 %.

## 4. Qué significa para el proyecto

1. **El perfil Markov no es un detector general.** Funciona para **sustitución de cuenta** (otra persona usa la cuenta: CLUE S1, AUC 0,82-0,87) y no para **credenciales robadas usadas por un atacante junto con el dueño** (LANL, AUC 0,47-0,61): ahí las transiciones del atacante son una fracción mínima del día y la LLR media se diluye. Esto acota P-04: el reemplazo del LSTM se justifica por identidad, no por "detección de ataques" en general.
2. **La señal que sí sirve en autenticación es la novedad:** "esta cuenta se autenticó contra un equipo que nunca había usado" (rareza de destino) casi triplica el recall de ISO con la misma FPR y tiene una PR-AUC de 36 a 114 veces la prevalencia. En el dominio del agente, el análogo es "proceso, carpeta o destino de red nunca vistos por este usuario" [I]: un detector simple, explicable ("primer acceso a X") y en línea, candidato natural a sumarse al OR (decisión del autor).
3. **El OR en tercios desperdicia presupuesto** en un detector que no aporta en ese dominio. El reparto tiene que fijarse por dominio: un modelo, calibraciones distintas (`00_supuestos_y_dudas.md`).
4. **El umbral por cuantil móvil queda validado en datos nuevos** (`23_`): sin etiquetas, la FPR observada cae donde se pide.
5. Limitación: parte de la señal de LANL es volumen (los atacados son cuentas activas; PC destino distintos solo da AUC 0,84 en DEV). LANL es autenticación de una red de 2015, no telemetría de host del agente: ninguna cifra se transfiere sin más.
