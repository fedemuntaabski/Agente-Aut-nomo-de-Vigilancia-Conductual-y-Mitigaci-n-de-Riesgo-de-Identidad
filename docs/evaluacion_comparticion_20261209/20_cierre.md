# 20. Cierre del goal del 10/12: ronda 5 y regla de identidad

Plan: `alternativas_proximo_goal.md`, sección "Plan del próximo /goal" (versión del 09/12). Rama `evaluacion/comparticion`, sin PR a `main`. **El default no cambió.** No se prendió AWS. El contrato JSON del evento no se tocó.

## Criterios

### Fase R (`19_ronda5.md`)

| criterio | cifra | estado |
|---|---|---|
| C-R1: Q1–Q4 pasan | Q1 2/2, Q2 54/54, Q3 53/61 = 86,9 %, Q4 todos | **pasa** |
| C-R2: ≥ 3 positivos | 8 de 61 | **pasa** |
| C-R3: precision del censo ≥ 0,20 | 0,131 (Wilson 0,068–0,238) | **no pasa** |

Decisión preregistrada aplicada por `r5_analisis.py`: **se cierra la línea y se documenta como límite**.

### Fase I (regla de identidad detrás de un flag)

Condición de entrada: C-R1, C-R2 y C-R3. Como C-R3 no pasa, la fase no se ejecutó (ni preregistro `20_regla_identidad.md`, ni código, ni flag).

| criterio | estado |
|---|---|
| C-I1: alertas nuevas en la ventana puntuada ≤ 5 | **sin validar** (fase no habilitada) |
| C-I2: recupera el positivo de R4 (U54, 2022-01-18) | **sin validar** (fase no habilitada) |
| C-I3: demos iguales con el flag encendido | **sin validar** (fase no habilitada) |
| C-I4: regresión `--camino iso` con el flag apagado | **sin validar** (no hubo cambio en la API) |
| C-I5: tests y cobertura ≥ 85 % | **sin validar** (no hubo código nuevo) |

### Fase P (PR a `main`)

| criterio | estado |
|---|---|
| C-P1: PR abierto y CI verde en el PR | **sin validar**: el texto del goal no autorizó abrir el PR (decisión del autor) |

## Desvíos declarados

- **Ruta de la planilla**: el plan esperaba `G:\Analista\Etiquetado_ronda5\planilla_ronda5_entrega_1.csv`. En esta máquina no hay unidad `G:`; se usó `planilla_ronda5_entrega_vani.csv` de la raíz (commit del autor `5b7eaac`), que es la que indicó el autor al lanzar el goal.
- **Ruta del sandbox**: los datos están en `data/data/sandbox/` y no en `data/sandbox/` (la ruta por defecto de `r5_analisis.py` y de otros scripts de `scripts/revision/`). Se pasó `--dir` sin cambiar código. La clave se verificó por sha (`1975e00c…`) antes de `congelar`, sin abrirla. Si el anidamiento `data/data` no es intencional, los scripts que usan la ruta por defecto fallan hasta moverlo.
- **Lecturas posteriores**: identidad sola 3/8 (0,375) y la frecuencia de `public_share_password_changed disabled=True` en los positivos se informan en `19_ronda5.md` como observaciones; no deciden (preregistro estricto).

## Qué queda para el autor

1. **PR de `evaluacion/comparticion` a `main`**: sin bloqueos técnicos; checklist en `18_cierre.md` (sumar los commits de la ronda 5, que solo agregan docs y reportes).
2. **B** (eventos de identidad en el host): la ronda 5 no la justifica por métricas (0,131). Sigue siendo una mejora de producto (el sistema se llama "riesgo de identidad" y el host no ve identidad); si se hace, el 3/8 de identidad sirve como indicio para preregistrar una regla nueva en el host.
3. **Segundo analista**: sigue siendo lo único que ataca la circularidad; 4 de los 8 positivos de la ronda 5 son de compartición, la categoría donde la circularidad pesa.
