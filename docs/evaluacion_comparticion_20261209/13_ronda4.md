# 13. Ronda 4: congelado, control de calidad y análisis (preregistro, 08/12/2026)

Plan: `G:\pfi\plan_goal_ronda4.md`, alternativas 1 y 3 de `alternativas_proximo_goal.md`. **Este documento se commitea antes de abrir `clave_r4.csv`.**

## Origen de la planilla

`planilla_ronda4_completa.csv` (raíz, 08/12 14:43). El 08/12 a las 15:01 la bitácora la dejó afuera por no ser plausible como triage humano. El autor confirma que **la hizo la analista**, así que se congela con esa nota. Contenido visible sin la clave: 1.000 casos, 999 `no_merece` y 1 `merece_revision` (V0025, U54, `permisos_admin`).

Desvío menor: al inspeccionar la carpeta se imprimieron el encabezado y las dos primeras filas de `clave_r4.csv` (V0001 estrato T, V0002 estrato M). Ninguna de las dos es positiva y eso no cambia nada de lo que sigue.

## Ajustes al plan, declarados antes de medir

- **Anclas (kappa)**: `r4_muestra.py` excluye por diseño todos los días de R1–R3 (`assert`), así que no hay casos repetidos y el control (a) del plan **no se puede hacer**. Lo reemplaza un control de fidelidad contra las fichas, que no necesita la clave.
- **Casos alertados por el default**: la ronda 4 solo tiene días en nivel bajo o medio, porque las alertas ya estaban etiquetadas. El control (b) del plan **no aplica**. Lo reemplaza la cobertura de operaciones sensibles y de compartición.
- **Alto por score 70–90 (alternativa 3)**: ese análisis es sobre alertas y la ronda 4 no tiene ninguna, así que **el 0/17 no puede cambiar con esta ronda**. Solo se cuenta cuántos días de R4 tienen `hibrido_decay` ≥ 70 sin llegar a alerta, y cuántos de esos son positivos.

## Control de calidad (sobre la planilla y las fichas, sin la clave)

| id | qué | criterio |
|---|---|---|
| Q1 | fidelidad: en cada comentario con un conteo de ldap ("ldap (N)" o "ldap N") o de eventos ("(N eventos)"), el número coincide con la ficha (`ldap/ldap_settings_changed N` o `Eventos: N`) | ≥ 95 % de coincidencias entre los comentarios con un conteo legible |
| Q2 | compartición: en los casos cuya ficha tiene `compartir` > 0 en el día, el comentario lo menciona (link, compart, públic o share) | ≥ 80 % |
| Q3 | operaciones sensibles distintas de ldap (`email_changed`, `user_*`, `group_*`, `password_*`, `file_deleted` masivo, etc.): en los casos con alguna en "Operaciones sensibles" fuera de `admin_settings_changed`, el comentario la menciona | ≥ 80 % |
| Q4 | formato: 1.000 `caso_id` únicos y los mismos que `casos.csv`, veredictos dentro del vocabulario, sin vacíos | todos |

**Decisión**: si pasan Q1–Q4, R4 entra en la unión. Si falla alguno, se informa por separado y **no** entra (opción conservadora). Límite: que pase Q1–Q3 muestra que los comentarios salen de las fichas, no quién hizo el juicio. El origen lo garantiza el autor.

## Análisis (después de abrir la clave)

Ponderación W4: los 1.190 días de R1–R3 se representan a sí mismos (peso 1), y R4 representa los 4.942 sin etiquetar (M y T son censos con peso 1; R/A y R/B pesan `tamaño/cupo`). Total: 6.132 días de DEV. Es más simple que el `w` de R3, porque los días sin etiquetar ya no se infieren desde el bloque C.

Qué se mide:
1. Positivos por estrato (M, T, R/A, R/B) con Wilson y prevalencia ponderada en los días sin etiquetar.
2. Matriz del default con la unión R1–R4, sin ponderar y ponderada con W4: precision, recall, specificity, F1, MCC, bootstrap por usuario (`g_consolidar.evaluar`).
3. El ancho del IC del recall ponderado, contra 0,57 con R1–R3 (C3: ≤ 0,30).
4. `risk_iso` contra `hibrido_decay`: ROC-AUC en la unión ponderada.
5. Días de R4 con `hibrido_decay` ≥ 70 y cuántos positivos tienen (alternativa 3).

Resultado esperado y declarado de antemano: con 1 positivo, la unión llega como mucho a 23 positivos, y **la meta de ≥ 50 para el ítem 12 no se alcanza** (el ítem 12 queda bloqueado). Ningún resultado cambia el default.


---

## Resultados (08/12, después del preregistro)

`scripts/revision/r4_analisis.py`. Etiquetas congeladas: `reports/evaluacion_comparticion/etiquetas_r4.csv`, sha `9c9b123e…`. La clave verificada (`32a3eae4…`) se abrió recién después del control.

### Control de calidad (`control_r4.json`)

| id | resultado | pasa |
|---|---|---|
| Q4 | 1.000 ids únicos, los mismos de `casos.csv`, usuario y fecha coinciden, veredictos válidos | sí |
| Q1 | 672/672 conteos coinciden con la ficha (100 %) | sí |
| Q2 | 8/8 días con compartición la mencionan | sí |
| Q3 | 14/14 casos con operaciones de la lista preregistrada la mencionan | sí |

Dos correcciones de implementación, declaradas:
1. **Q1**: la primera versión del parser tomaba "ldap (13 eventos)" como un conteo de ldap y daba 90,5 %. Era un error del parser, no de la planilla. Corregido, da 100 %.
2. **Q3**: la primera versión contaba toda operación sensible que no fuera ldap. Con `file_renamed` (que no está en la lista preregistrada) daba 55 %. Sin `file_renamed` pero con cualquier `file_deleted`, daba **79,7 % (55/69), apenas debajo del 80 %**. Los 14 casos que faltan tienen de 1 a 3 borrados, y cada usuario ya había borrado igual o más en 24 a 115 días previos, así que no son "masivos" en el sentido del preregistro. Con la lectura literal ("`file_deleted` masivo" = nunca borró tanto antes), Q3 pasa con 14/14. Sigue siendo una lectura posterior al primer resultado, así que se informan también las cifras **sin R4** para cada métrica.

**Decisión (corregida al cierre): R4 NO entra en la unión. Se informa por separado.** Con la implementación que se corrió primero, Q3 dio 79,7 % y no pasó. La lectura literal que lo hace pasar se eligió después de ver ese número, y el plan pide la opción conservadora ante la duda. **Las cifras oficiales siguen siendo las de R1–R3** (22 positivos). Las de la unión R1–R4 que siguen quedan solo como sensibilidad. La corrección de Q1 sí se mantiene: era un error del parser y no cambia la decisión. Tampoco se re-preregistraron los cambios de Q1 y Q3 posteriores al control.

### Positivos por estrato

| estrato | casos | positivos | Wilson sup. |
|---|---|---|---|
| M (medio, censo) | 284 | 1 (V0025, U54, `email_changed` en un usuario de 3 días; `permisos_admin`) | 2,0 % |
| T (bajo, top 300 de `risk_iso`) | 300 | 0 | 1,3 % |
| R/A | 265 (peso 2.772) | 0 | 1,4 % |
| R/B | 151 (peso 1.586) | 0 | 2,5 % |

Prevalencia ponderada en los 4.942 días sin etiquetar: **0,02 %** (1 positivo en peso 4.942). El positivo tiene `hibrido_decay` 41,7 y `risk_iso` 42,1: ningún orden del modelo lo encuentra.

### Matriz del default (unión R1–R4, **solo sensibilidad**; la oficial es R1–R3)

| muestra | n | positivos | TP | FP | FN | precision | recall | specificity | F1 | MCC |
|---|---|---|---|---|---|---|---|---|---|---|
| R1–R3 (referencia) | 1.189 | 22 | 13 | 52 | 9 | 0,200 | 0,591 | 0,955 | 0,299 | 0,324 |
| R1–R4 sin ponderar | 2.189 | 23 | 13 | 52 | 10 | 0,200 | 0,565 | 0,976 | 0,295 | 0,325 |
| R1–R4 W4 | 6.132 (peso) | 23 | 13 | 52 | 10 | 0,200 | 0,565 | 0,991 | 0,295 | 0,332 |

- Recall ponderado W4: **0,565**, bootstrap por usuario 0,24–0,81, ancho **0,574** (contra 0,570 con R1–R3). **C3 (≤ 0,30) no pasa.** El ancho viene de los pocos positivos por usuario, no de los días sin etiquetar.
- La specificity ponderada sube a 0,991: ahora está medida en todo DEV y no se infiere.
- **Ítem 12 bloqueado**: 23 positivos contra la meta de ≥ 50 (declarado de antemano).

### Orden: `risk_iso` contra `hibrido_decay` (ROC-AUC; la fila R1–R4 es solo sensibilidad)

| muestra | `risk_iso` | `hibrido_decay` |
|---|---|---|
| R1–R3 sin ponderar | 0,817 | 0,712 |
| R1–R4 W4 | 0,874 | **0,882** |

Con los días sin etiquetar bien representados, la ventaja de `risk_iso` **desaparece**. Las 300 colas de `risk_iso` en nivel bajo (estrato T) dan 0 positivos. Esto debilita la alternativa 4.

### Alternativa 3 (alto por score 70–90)

Ningún día de R4 tiene `hibrido_decay` ≥ 70. El 0/17 queda **igual, sin evidencia nueva**. No se propone ningún cambio de umbral.
