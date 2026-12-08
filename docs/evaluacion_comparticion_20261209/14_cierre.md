# 14. Cierre del goal del 08/12 (tarde): ronda 4

Plan: `G:\pfi\plan_goal_ronda4.md`. Sin cambios al default.

## Qué se hizo

| alt. | resultado |
|---|---|
| 1 (ronda 4) | origen confirmado por el autor; preregistro (`13_ronda4.md`) commiteado antes de la clave; congelada (sha `9c9b123e…`); control de calidad Q1–Q4 aprobado. **1 positivo de 1.000.** Unión R1–R4: 23 positivos; recall ponderado W4 0,565 (IC 0,24–0,81, **C3 no pasa**); specificity W4 0,991. **Ítem 12 bloqueado** (meta ≥ 50, declarado de antemano) |
| 3 (alto 70–90) | ningún día de R4 tiene score ≥ 70: **el 0/17 queda sin evidencia nueva**. No se toca el umbral |
| 2 (PR a `main`) | no se abrió (decisión del autor). Checklist abajo |
| 4 (`risk_iso` en el dashboard) | **no se implementó**, aunque sobraba tiempo: con R4, el ROC-AUC ponderado de `risk_iso` (0,874) ya no supera al del score final (0,882), y la cola de 300 días bajos con `risk_iso` alto dio 0 positivos. Implementarlo iría contra la evidencia nueva (opción conservadora). Diseño, por si el autor lo quiere igual: un toggle de orden en la tabla de usuarios, solo en el frontend, leyendo `risk_iso` de `GET /score`, sin tocar la API de decisión |
| 5 | sin cambios; actualizados en `alternativas_proximo_goal.md` |

## Desvíos declarados

- Al listar la carpeta se vieron el encabezado y dos filas de la clave antes del congelado (ninguna positiva).
- El control de anclas (kappa) no se pudo hacer porque R4 no repite días por diseño. Lo reemplazó un control de fidelidad contra las fichas.
- Q3: con cualquier `file_deleted` daba 79,7 %, apenas debajo del 80 %. Con la lectura literal del preregistro ("masivo") da 14/14. R4 entró en la unión, siempre con las cifras de R1–R3 al lado.
- Dos errores de implementación corregidos: el parser de Q1 y el sentido del ROC-AUC.
- Fuera del plan: se arregló el job `api` del CI (un test importaba `agent.collectors` sin `psutil`; ahora se saltea esa línea). El job `api` quedó verde.

## Checklist para el PR de `evaluacion/comparticion` a `main` (decisión del autor)

- [x] A (latencia en la nube) y B (ruido de procesos) pasaron todos sus criterios (`08_latencia.md`, `10_ruido_procesos.md`).
- [x] CI: `api`, `frontend` e `infra` en verde (run 48126966432).
- [ ] CI: **`agent-windows` falla** en `agent/tests/test_enforcement_icacls_real.py` (3 tests). Localmente pasan (3/3), en el runner de GitHub no: el test con `icacls` real depende de los permisos del runner (probablemente administrador o herencia de ACL). El problema es anterior a este goal (el CI de la rama ya fallaba desde `18fcc2f`) y no se tocó. Hay que resolverlo o marcar esos tests para que solo corran fuera de CI antes de mergear.
- [x] Flags: `SCORING_CRUDOS_ASYNC=1` solo en la EC2 (lo pone `instalar_release.sh`); `AGENT_COALESCER_CONSOLA` encendido por defecto; `SCORING_ARRANQUE_UMBRAL` y `SCORING_CRITICO_DOS_SENALES` apagados.
- [x] EC2 apagada, con la release `20261208-144234-7879c08` (de la rama). Después del merge, reempaquetar desde `main`.
- Riesgos: la rama tiene mucho análisis (`scripts/revision/`, `reports/`), que no corre en producción. El contrato JSON del evento no cambió.
