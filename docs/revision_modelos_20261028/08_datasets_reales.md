# Cómo avanzar con datasets reales (nunca sintéticos)

Complementa `Datasets reales complementarios a CLUE-LDS.md` (licencias y fichas) y `DATASETS.md`.

## El límite actual

- **CLUE-LDS** es real pero no tiene ataques: con él solo se miden FPR proxy, carga de alertas, estabilidad y consistencia. Ninguna ROC/recall real.
- **OpTC** tiene ataques reales (red team humano) pero hoy solo el rango AIA-501-525: 1 host atacado (SysClient0501), 3 usuario-días positivos → no hay ROC.
- Por eso "mejorar ROC/recall" requiere primero **más positivos reales**.

## Opciones ordenadas

| prioridad | fuente | etiquetas | qué permite medir | esfuerzo | riesgo |
|---|---|---|---|---|---|
| 1 | **OpTC ampliado** | Ground truth del red team (`data/OpTCRedTeamGroundTruth.pdf`) | ROC/recall/FPR host-día y host-hora; tiempo a la alerta; entrenar modelo de dominio host con benignos | Descarga de varios rangos (GB por rango-día) + extracción con `scripts/optc/extraer_ecar_detalle.py` | Ataque externo APT (no insider); prevalencia ínfima |
| 2 | **Revisión por analista** sobre alertas reales de CLUE (precision@k, 2 revisores, kappa) | Juicio humano | Única precisión real dentro de CLUE | Una tarde para 50 alertas | Subjetivo |
| 3 | **Telemetría propia del agente** en 2+ equipos reales varios días + bitácora de actividades realmente ejecutadas (p. ej. copiar una carpeta a un USB, usar otra cuenta) | Bitácora de hechos reales | FPR en el dominio del agente; detección de acciones reales | Semanas de calendario | Pocos usuarios; las acciones "de ataque" las ejecuta una persona real (no inyectadas), confirmar con el autor que esto cuenta como no sintético |
| 4 | **RUU (Columbia)** | Masqueraders humanos | Masquerade en host Windows (proceso/archivo) | Firmar acuerdo; sitio no respondió | Masqueraders en otro equipo; sin red ni login |
| 5 | **TWOS (SUTD)** | Masqueraders e insiders humanos en un juego | Masquerade + insider con logon y HTTP | Disponibilidad sin confirmar | Sitio caído |
| 6 | **LANL 2015 (multi-source)** | `redteam.txt`: eventos de autenticación del red team real | Detección de credenciales comprometidas (solo auth) | Ya evaluado antes ("anonimización excesiva") | Solo autenticación; casi nada del feature set aplica |

**Descartados por sintéticos:** CERT r4.2-r6.2 (usuarios y ataques generados), WUIL (masqueraders por scripts), S2/S3 del benchmark propio. OTRF/Mordor: ataques reales de laboratorio pero sin línea base de usuario.

## OpTC ampliado: qué bajar

Hosts atacados según el ground truth [V, PDF págs. 1-3]:

- **Día 1 (23/09/2019):** SysClient0201, 0402, 0660, DC1, y los 14 a los que se pivoteó desde DC1: 0104, 0170, 0205, 0255, 0321, 0355, 0419, 0462, 0503, 0559, 0609, 0771, 0874, 0955.
- **Día 2 (24/09):** 0501 (ya disponible), 0811, 0974, 0005; reinfección nocturna: 0010, 0069, 0203, 0358, 0618, 0851.
- **Día 3 (25/09):** "Malicious Upgrade" (notepad++ troyanizado, meterpreter) en SysClient0051 y SysClient0351 [V, PDF pág. 4].

El autor confirmó (28/10) que puede bajar más días y rangos. Rangos de archivos AIA a pedir (cada archivo cubre 25 hosts): los que contengan esos números, p. ej. AIA-001-025 (0005, 0010), 051-075 (0051, 0069), 351-375 (0351, 0355, 0358), 101-125, 151-175, 201-225, 251-275, 301-325, 351-375, 401-425, 451-475, 501-525 (ya), 551-575, 601-625, 651-675, 751-775, 801-825, 851-875, 951-975, más DC. **Verificar los nombres exactos de rango en el Drive/DataPort antes de bajar** [I].

Días: los de ataque (23, 24, 25/09) y los benignos completos previos (17-22/09) para entrenar. Hay 2,6 TB libres en G: [V].

## Diseño de evaluación con OpTC (sin sintéticos)

1. **Split por tiempo y por host:** entrenar el modelo de dominio host solo con días benignos (≤ 22/09); evaluar en 23-25/09.
2. **Positivos:** host-hora (y host-día) dentro de las ventanas del ground truth para los hosts listados; negativos: resto de host-horas de esos días. Ventanas con incertidumbre (p. ej. persistencia nocturna) se excluyen o se reportan aparte.
3. **Métricas:** ROC-AUC, PR-AUC con prevalencia, recall a FPR 1 % y 5 %, tiempo hasta la primera alerta; IC bootstrap por host.
4. **Comparaciones:** ISO-CLUE transferido (línea base del piloto), ISO-host reentrenado, Markov por usuario, ECOD. Mismo protocolo fijado antes de mirar resultados; separar hosts DEV/HOLDOUT (p. ej. Día 1 = DEV, Día 2 = HOLDOUT) y usar HOLDOUT una sola vez.
5. **No mezclar** cifras OpTC con las de CLUE.

## Qué decir en la tesis

"Las métricas de detección se obtienen únicamente sobre ataques ejecutados por humanos (red team de DARPA OpTC). CLUE-LDS, sin ataques, aporta tasa de falsos positivos sobre días reales y carga de alertas. Los escenarios inyectados del benchmark propio se reportan como ensayo de sensibilidad, no como desempeño."
