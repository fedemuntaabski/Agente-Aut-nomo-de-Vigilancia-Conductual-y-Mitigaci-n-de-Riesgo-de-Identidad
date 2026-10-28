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

(se completa al terminar)

## 4. Qué significa para el proyecto

(se completa con HOLDOUT)
