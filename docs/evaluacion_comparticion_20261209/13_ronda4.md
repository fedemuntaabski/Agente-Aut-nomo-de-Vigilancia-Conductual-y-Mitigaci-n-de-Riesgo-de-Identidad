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
