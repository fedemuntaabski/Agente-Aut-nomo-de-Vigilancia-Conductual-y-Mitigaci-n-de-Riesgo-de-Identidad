# 14. Cierre del goal del 08/12 (tarde): ronda 4

Plan: `G:\pfi\plan_goal_ronda4.md`. Sin cambios al default.

## Qué se hizo

| alt. | resultado |
|---|---|
| 1 (ronda 4) | origen confirmado por el autor; preregistro (`13_ronda4.md`) commiteado antes de la clave; congelada (sha `9c9b123e…`); control de calidad: Q1, Q2 y Q4 pasan; **Q3 no pasa con el criterio aplicado primero (79,7 %)**, así que R4 **se informa por separado y no entra en la unión** (opción conservadora). **1 positivo de 1.000.** Las cifras oficiales siguen siendo las de R1–R3. Como sensibilidad, la unión R1–R4 daría 23 positivos, recall ponderado 0,565 (IC 0,24–0,81, C3 no pasa) y specificity 0,991. **Ítem 12 bloqueado** (meta ≥ 50, declarado de antemano) |
| 3 (alto 70–90) | ningún día de R4 tiene score ≥ 70: **el 0/17 queda sin evidencia nueva**. No se toca el umbral |
| 2 (PR a `main`) | no se abrió (decisión del autor). Checklist abajo |
| 4 (`risk_iso` en el dashboard) | **no se implementó**, aunque sobraba tiempo (desvío declarado). (1) La API no expone `risk_iso` en ninguna respuesta (solo existe dentro de `hybrid_service.py`), así que mostrarlo obliga a cambiar el contrato de salida, y el plan prohíbe tocar la API de score. (2) La cola de los 300 días bajos con `risk_iso` más alto dio 0 positivos en R4. Diseño, por si el autor lo quiere igual: un toggle de orden en la tabla de usuarios, solo en el frontend, leyendo `risk_iso` de `GET /score`, sin tocar la API de decisión |
| 5 | sin cambios; actualizados en `alternativas_proximo_goal.md` |

## Desvíos declarados

- Al listar la carpeta se vieron el encabezado y dos filas de la clave antes del congelado (ninguna positiva).
- El control de anclas (kappa) no se pudo hacer porque R4 no repite días por diseño. Lo reemplazó un control de fidelidad contra las fichas.
- Q3: con cualquier `file_deleted` daba 79,7 %, apenas debajo del 80 %. La lectura "masivo", que da 14/14, se eligió después de ver ese número y sin re-preregistrar. Por eso se aplicó la opción conservadora: **R4 queda fuera de la unión**.
- Dos errores de implementación corregidos: el parser de Q1 y el sentido del ROC-AUC.
- Fuera del plan: se arregló el job `api` del CI (un test importaba `agent.collectors` sin `psutil`; ahora se saltea esa línea). El job `api` quedó verde.

## Checklist para el PR de `evaluacion/comparticion` a `main` (decisión del autor)

- [x] A (latencia en la nube) y B (ruido de procesos) pasaron todos sus criterios (`08_latencia.md`, `10_ruido_procesos.md`).
- [x] CI: `api`, `frontend` e `infra` en verde (run 48126966432).
- [ ] CI: **`agent-windows` falla** en `agent/tests/test_enforcement_icacls_real.py` (3 tests). Localmente pasan (3/3), en el runner de GitHub no: el test con `icacls` real depende de los permisos del runner (probablemente administrador o herencia de ACL). El problema es anterior a este goal (el CI de la rama ya fallaba desde `18fcc2f`) y no se tocó. Hay que resolverlo o marcar esos tests para que solo corran fuera de CI antes de mergear.
- [x] Flags: `SCORING_CRUDOS_ASYNC=1` solo en la EC2 (lo pone `instalar_release.sh`); `AGENT_COALESCER_CONSOLA` encendido por defecto; `SCORING_ARRANQUE_UMBRAL` y `SCORING_CRITICO_DOS_SENALES` apagados.
- [x] EC2 apagada, con la release `20261208-144234-7879c08` (de la rama). Después del merge, reempaquetar desde `main`.
- Riesgos: la rama tiene mucho análisis (`scripts/revision/`, `reports/`), que no corre en producción. El contrato JSON del evento no cambió.
