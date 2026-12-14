# Segundo analista sobre la ronda 1 (14/12)

Planilla: `planilla_analista.csv` (raíz), entregada el 14/12/2026. Script: `scripts/revision/l_segundo_analista.py` → `reports/evaluacion_comparticion/l_segundo_analista.json`. Solo lectura: no cambia etiquetas ni default.

## Qué es

Los mismos **403 casos de la ronda 1** (C001–C403, mismas fichas, misma propuesta ciega) que revisó Vani el 07/12, pero con otra persona en las columnas `analista_confirma`/`veredicto_analista`. La columna `analista` quedó vacía.

- Revisó **100 de 403**: C001–C081 y los 19 casos que la propuesta ciega marcó `merece_revision` o `no_se_puede_saber` (C085, C106, C113, …, C364). Los otros 303 están en blanco.
- Confirmó 79 y corrigió 21 (Vani: 389 y 14 sobre 403). Solo 4 correcciones traen comentario.

## Acuerdo

| par (100 casos) | acuerdo | kappa |
|---|---|---|
| propuesta ciega vs Vani | 0,97 | 0,886 |
| propuesta ciega vs segundo analista | 0,79 | 0,385 |
| **Vani vs segundo analista** | **0,80** | **0,389** |

Positivos en los 100: Vani 14, segundo analista 26. Hay 20 discrepancias:

- **16 casos que Vani dejó en `no_merece` y él sube a `merece_revision`**. En 12 la categoría es `automatizacion`, 9 de ellos de U34 (el goteo de `login_attempt` cada 32 s que tiene todos los días). El protocolo (§ automatización, ejemplo A2) los pone como `no_merece` de forma explícita. Otros dos son 4 o 5 logins sueltos con categoría `ninguna` (C012, C054). Se suman C013 (la carpeta de equipo que Vani explicó como sincronización), C180 (11 intentos de login en 38 s) y C234.
- **4 casos que Vani dejó en `merece_revision` y él baja a `no_merece`**, sin comentario: C085 (borra 5.711 archivos, máximo previo 44), C106 (lee 7.618 archivos nunca vistos, 5 veces su máximo), C223 y C364.

El comentario de C234 es un fragmento pegado del motivo, no una justificación.

## Efecto en las métricas del default (D1 + D5 + 3d)

| conjunto | TP / FP / FN | precision | recall |
|---|---|---|---|
| 100 casos, Vani | 11 / 14 / 3 | 0,440 | 0,786 |
| 100 casos, segundo analista | 11 / 14 / 15 | 0,440 | 0,423 |
| unión R1–R3, Vani (**oficial**) | 13 / 52 / 9 | **0,200** | **0,591** |
| unión con el segundo analista en sus 100 | 13 / 52 / 21 | 0,200 | 0,382 |
| ídem, sin las 12 `automatizacion` | 12 / 53 / 11 | 0,185 | 0,522 |

La precision no se mueve: entre las alertas, él suma 3 positivos (C013, C014, C180) y quita otros 3 (C085, C106, C364). Lo que baja es el recall, porque agrega positivos que el sistema no alerta. Casi todos son ritmo de máquina habitual, que el protocolo excluye.

## Decisión

**Las cifras oficiales no cambian** y siguen siendo las de Vani (R1–R3). Motivos: la revisión cubre el 25 % de la ronda, no tiene firma, sus correcciones van contra una regla explícita del protocolo (A2) y en 4 casos baja días con volúmenes de 40 a 130 veces el máximo propio sin explicar por qué. Se registra como **limitación**: un segundo juicio independiente sobre los mismos casos da kappa 0,39 contra Vani (0,89 de Vani contra la propuesta, con efecto de ancla). Es decir, la etiqueta "merece revisión" depende bastante de quién la pone, y el recall de 0,591 se tiene que leer con ese margen.

Para que el segundo analista cuente de verdad haría falta que complete los 403 casos aplicando el protocolo (sobre todo A2), que firme la planilla y que justifique las correcciones. Si eso pasa, se vuelve a correr `l_segundo_analista.py` sin tocar nada.
