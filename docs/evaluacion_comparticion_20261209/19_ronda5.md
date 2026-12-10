# 19. Ronda 5: censo de operaciones de identidad y permisos (resultado)

Preregistro: `16_censo_identidad.md`. Plan: `alternativas_proximo_goal.md`, fase R. El default no cambió.

## Origen de la planilla y rutas

- Planilla: `planilla_ronda5_entrega_vani.csv` en la raíz del repo (commit del autor `5b7eaac`, "planilla 5"; sha256 `85a8f2cb…`). El plan esperaba `G:\Analista\Etiquetado_ronda5\planilla_ronda5_entrega_1.csv`; en esta máquina no existe la unidad `G:`. Se usó la de la raíz, que es la que indicó el autor al lanzar el goal.
- Los datos del sandbox están en `data/data/sandbox/` (no en `data/sandbox/`, la ruta por defecto de `r5_analisis.py`). Se corrió con `--dir data/data/sandbox/20261209/r5`, sin tocar el script. Antes de `congelar` se verificó por sha que la clave sellada es la del 09/12 (`1975e00c…`), sin abrirla.

## Control de calidad (antes de abrir la clave)

Commiteado en `81688f9` (planilla congelada `reports/evaluacion_comparticion/etiquetas_r5.csv` + `control_r5.json`) antes de correr `analizar`.

| id | cifra | criterio | estado |
|---|---|---|---|
| Q1 fidelidad de conteos | 2 de 2 | ≥ 95 % | pasa |
| Q2 compartición mencionada | 54 de 54 | ≥ 80 % | pasa |
| Q3 operaciones sensibles mencionadas (lectura estricta) | 53 de 61 = 86,9 % | ≥ 80 % | pasa |
| Q4 formato | 61 filas, mismos ids, usuario y fecha coinciden, veredictos válidos, sin vacíos | todos | pasa |

Los 8 casos que no nombran una operación (I013, I021, I025, I027, I035, I036, I038, I053) son shares internos habituales; el comentario dice "share interno" o "comparte", pero no nombra `permission_changed` ni otra palabra de la lista. Todos son `no_merece`.

## Resultado (`r5_analisis.py analizar` → `resumen_r5.json`)

Veredictos: 8 `merece_revision`, 53 `no_merece`, 0 `no_se_puede_saber`.

| población | positivos / casos | precision | Wilson 95 % |
|---|---|---|---|
| **censo completo** (identidad o `permission_changed`) | **8 / 61** | **0,131** | 0,068 – 0,238 |
| identidad (`email_changed`, `user_deleted`, `user_added_to_group`, `user_removed_from_group`) | 3 / 8 | 0,375 | 0,137 – 0,694 |
| solo `permission_changed` | 5 / 53 | 0,094 | 0,041 – 0,203 |

Censo ponderado = 0,131 (peso 1 en todos los casos). Ventana puntuada: 0 casos del censo; el único día de identidad con score sigue siendo el positivo de R4 (U54, 2022-01-18, `hibrido_decay` 41,7, sin alerta). Recall del default en la categoría: **no medible** (como se preregistró).

### Positivos

| caso | usuario | fecha | operación | categoría (2.ª) | sev. | qué marcó la analista |
|---|---|---|---|---|---|---|
| I023 | U39 | 2019-03-26 | `permission_changed` | comparticion_externa | 1 | primer link público, editable, pone y saca la contraseña |
| I026 | U38 | 2018-11-30 | `email_changed` | permisos_admin | 2 | cambia el mail de otra cuenta (U59), nunca antes, rol external |
| I028 | U30 | 2018-11-28 | `permission_changed` | comparticion_externa | 1 | edición pública y saca la contraseña del link |
| I031 | U30 | 2018-12-03 | `permission_changed` | descarga_masiva (comparticion_externa) | 2 | 643 lecturas de carpetas ajenas + carpeta compartida afuera |
| I045 | U30 | 2018-10-08 | `user_added_to_group` | permisos_admin (descarga_masiva) | 1 | 4 altas en ráfaga sin historia + 433 lecturas de una carpeta nueva |
| I049 | U38 | 2018-07-09 | `permission_changed` | comparticion_externa | 1 | link público editable sobre carpeta de 266 rutas |
| I051 | U09 | 2018-10-04 | `permission_changed` | comparticion_externa | 1 | saca la contraseña del link |
| I052 | U30 | 2019-10-01 | `user_deleted`, `user_removed_from_group` | permisos_admin (horario_atipico) | 2 | 3 bajas de usuario sin historia, cuenta casi inactiva, hora rara |

Categorías: compartición externa 4, permisos_admin 3, descarga masiva 1. U30 aporta 4 de los 8.

## Criterios y decisión

| criterio | cifra | estado |
|---|---|---|
| C-R1: Q1–Q4 pasan | ver tabla de control | **pasa** |
| C-R2: ≥ 3 positivos | 8 | **pasa** |
| C-R3: precision del censo ≥ 0,20 | 0,131 (Wilson sup. 0,238) | **no pasa** |

**Decisión preregistrada (la aplica el script): se cierra la línea y se documenta como límite.** La fase I (regla de identidad detrás de un flag) **no se ejecuta**.

## Lecturas posteriores (no deciden)

Estas observaciones salen de mirar el resultado; el preregistro fijó la precision del censo completo, y ante dos lecturas vale la más estricta.

- **Identidad sola da 3/8 = 0,375**, por encima del 0,20, pero con n = 8 el IC va de 0,14 a 0,69, y elegir el subgrupo después de ver el resultado es exactamente lo que el preregistro evita. Además las 8 operaciones son anteriores al corte y en la ventana puntuada hay **un solo** día de identidad: una regla "solo identidad" no tiene dónde medirse en DEV. Si el autor implementa B (`17_identidad_host.md`), una regla de identidad en el host se podría preregistrar de nuevo con este 3/8 como indicio, no como evidencia.
- **4 de los 5 positivos de `permission_changed` son de compartición** (sacar la contraseña de un link público: I023, I028, I051; link editable sobre ≥ 100 rutas: I049). Es la línea de compartición que ya cubre 3d, y la analista los marca por las señales que nombra su protocolo: tiene la misma circularidad parcial que el resto de la compartición. `public_share_password_changed` con `disabled=True` aparece en 3 de los 8 positivos; queda anotado como candidato si alguna vez hay etiquetas de otra persona.
- Los 53 `no_merece` de `permission_changed` son casi todos el patrón "ancla A6" (link sobre carpeta propia recién creada, 0 rutas previas): `permission_changed` por sí solo es ruido.

## Archivos

- `reports/evaluacion_comparticion/etiquetas_r5.csv` + `.sha256`, `control_r5.json`, `resumen_r5.json`, `r5_casos_etiquetados.csv`.
- Clave: `data/data/sandbox/20261209/r5/clave_r5.csv` (no versionada, sha `1975e00c…`).
