# Matriz de confusión del detector contra la revisión de la analista

Generado por `reports/matriz_confusion/matriz_confusion.py` (`congelar` y después `matriz`). Bootstrap con semilla 20261207 y 2000 réplicas.

## Entradas

| archivo | sha256 |
|---|---|
| planilla_revision_analista.csv | `02e02e15ddf738257aeb8251e99d0f15567742d60ec3a94eb5847114542862f2` |
| docs/etiquetado/planilla_analista.csv | `ae12df210b8bd72e11d8b2a1b0bec0679914730a4069de2767dfe9b2100a5d25` |
| reports/matriz_confusion/etiquetas_finales.csv (congelado antes de abrir la clave) | `cbb8e5ccd725cc198fca7c902db9264a07ff52d67e45d10b7063e41cdd2c9cdb` |
| docs/etiquetado/clave.csv | `2d15124a3b8ffeb0f4c984ab075259c6a76beaed76ec7c99cca4b0f09d02c0e6` |

## 1. Conteos crudos

**Revisión (paso 1).** 403 casos. Revisados: 403; confirmados: 389; corregidos: 14; no revisados: 0. "Corregido" quiere decir `analista_confirma = no`, cambie el veredicto, la categoría o los dos (ver §3).

**Etiquetas finales.** no_merece: 389, merece_revision: 14. Propuesta original: no_merece: 385, merece_revision: 17, no_se_puede_saber: 1.

**Clave (paso 3).** Los 403 caso_id están en la clave y coinciden en usuario y fecha con la planilla. Alertas: 163 (el protocolo dice 163). `alerta` coincide con `nivel_decay` ∈ {alto, critico} en todos los casos. La clave trae `estrato`, `peso` y un score continuo (`hibrido_decay`).

**Matrices.** Predicción = `alerta`; referencia = `veredicto_final`; positivo = `merece_revision`. La principal es *revisados*, con `no_se_puede_saber` excluido y sin ponderar.

| poblacion | no_se_puede_saber | ponderacion | VP | FP | FN | VN | n |
|---|---|---|---|---|---|---|---|
| revisados | excluido | sin_ponderar | 11 | 152 | 3 | 237 | 403 |
| revisados | excluido | ponderada | 11 | 152 | 62.800 | 5906.200 | 6132.000 |
| revisados | positivo | sin_ponderar | 11 | 152 | 3 | 237 | 403 |
| revisados | positivo | ponderada | 11 | 152 | 62.800 | 5906.200 | 6132.000 |
| revisados | negativo | sin_ponderar | 11 | 152 | 3 | 237 | 403 |
| revisados | negativo | ponderada | 11 | 152 | 62.800 | 5906.200 | 6132.000 |
| todos | excluido | sin_ponderar | 11 | 152 | 3 | 237 | 403 |
| todos | excluido | ponderada | 11 | 152 | 62.800 | 5906.200 | 6132.000 |
| todos | positivo | sin_ponderar | 11 | 152 | 3 | 237 | 403 |
| todos | positivo | ponderada | 11 | 152 | 62.800 | 5906.200 | 6132.000 |
| todos | negativo | sin_ponderar | 11 | 152 | 3 | 237 | 403 |
| todos | negativo | ponderada | 11 | 152 | 62.800 | 5906.200 | 6132.000 |

Con 0 casos no revisados y 0 `no_se_puede_saber` en las etiquetas finales, las seis variantes sin ponderar tienen las mismas celdas que la principal.

**Por estrato** (versión principal, sin ponderar):

| estrato | peso | n | merece_revision | VP | FP | FN | VN |
|---|---|---|---|---|---|---|---|
| alerta | 1 | 163 | 11 | 11 | 152 | 0 | 0 |
| usuario_con_alertas/bajo | 58.500 | 60 | 1 | 0 | 0 | 1 | 59 |
| usuario_con_alertas/medio | 7.900 | 60 | 0 | 0 | 0 | 0 | 60 |
| usuario_sin_alertas/bajo | 30.933 | 60 | 0 | 0 | 0 | 0 | 60 |
| usuario_sin_alertas/medio | 2.150 | 60 | 2 | 0 | 0 | 2 | 58 |

## 2. Métricas

**Versión principal.** IC 95 % de Wilson; F1 no es una proporción y no tiene IC de Wilson. Al lado van el IC por bootstrap remuestreando usuarios (56 usuarios) y la versión ponderada (estima la población; su IC es solo por bootstrap).

| metrica | valor | wilson_inf | wilson_sup | boot_usuario_inf | boot_usuario_sup | valor_ponderado | pond_boot_inf | pond_boot_sup |
|---|---|---|---|---|---|---|---|---|
| precision | 0.067 | 0.038 | 0.117 | 0.023 | 0.112 | 0.067 | 0.023 | 0.112 |
| sensibilidad | 0.786 | 0.524 | 0.924 | 0.384 | 1 | 0.149 | 0.025 | 1 |
| especificidad | 0.609 | 0.560 | 0.656 | 0.445 | 0.776 | 0.975 | 0.952 | 0.988 |
| vpn | 0.988 | 0.964 | 0.996 | 0.970 | 1 | 0.989 | 0.964 | 1 |
| f1 | 0.124 | — | — | 0.043 | 0.196 | 0.093 | 0.027 | 0.174 |
| exactitud | 0.615 | 0.567 | 0.662 | 0.465 | 0.772 | 0.965 | 0.933 | 0.985 |

Réplicas de bootstrap con métrica indefinida (denominador 0), sin ponderar: precision=0, sensibilidad=0, especificidad=0, vpn=0, f1=0, exactitud=0.

**Variantes** (valor puntual, sin ponderar; los IC están en `metricas.csv`):

| poblacion | no_se_puede_saber | precision | sensibilidad | especificidad | vpn | f1 | exactitud |
|---|---|---|---|---|---|---|---|
| revisados | excluido | 0.067 | 0.786 | 0.609 | 0.988 | 0.124 | 0.615 |
| revisados | negativo | 0.067 | 0.786 | 0.609 | 0.988 | 0.124 | 0.615 |
| revisados | positivo | 0.067 | 0.786 | 0.609 | 0.988 | 0.124 | 0.615 |
| todos | excluido | 0.067 | 0.786 | 0.609 | 0.988 | 0.124 | 0.615 |
| todos | negativo | 0.067 | 0.786 | 0.609 | 0.988 | 0.124 | 0.615 |
| todos | positivo | 0.067 | 0.786 | 0.609 | 0.988 | 0.124 | 0.615 |

**Por estrato:** en `por_estrato.csv`. Cada estrato es todo alerta o todo no alerta, así que dentro de cada uno solo se definen algunas métricas.

**Sin el usuario con más casos** (U34, 58 casos; quedan VP=7, FP=100, FN=3, VN=235):

| metrica | valor | ic_inf | ic_sup | valor_principal |
|---|---|---|---|---|
| precision | 0.065 | 0.032 | 0.129 | 0.067 |
| sensibilidad | 0.700 | 0.397 | 0.892 | 0.786 |
| especificidad | 0.701 | 0.650 | 0.748 | 0.609 |
| vpn | 0.987 | 0.964 | 0.996 | 0.988 |
| f1 | 0.120 | — | — | 0.124 |
| exactitud | 0.701 | 0.651 | 0.747 | 0.615 |

**Score continuo.** Curva precisión-sensibilidad sobre `hibrido_decay` en `curva_pr.csv` (versión principal). Precisión promedio: 0.300 sin ponderar y 0.097 ponderada; la prevalencia de positivos en la muestra es 0.035. El umbral que usa el modelo es la alerta de la clave (`nivel_decay` alto o crítico), así que la matriz en ese umbral es la principal. La alerta no es un corte único de `hibrido_decay`: el mínimo entre alertas es 8.79 y el máximo entre no alertas es 69.73. No se eligió ningún umbral nuevo.

## 3. Acuerdo entre la propuesta y la analista

Veredicto propuesto contra veredicto final, solo revisados (n = 403):

| propuesta | merece_revision | no_merece | no_se_puede_saber |
|---|---|---|---|
| merece_revision | 14 | 3 | 0 |
| no_merece | 0 | 385 | 0 |
| no_se_puede_saber | 0 | 1 | 0 |

| medida | valor |
|---|---|
| acuerdo_observado | 0.990 |
| kappa | 0.870 |
| kappa_ic_inf | 0.745 |
| kappa_ic_sup | 0.996 |
| ac1_gwet | 0.990 |
| pabak | 0.985 |
| acuerdo_especifico_merece_revision | 0.903 |
| acuerdo_especifico_no_merece | 0.995 |
| acuerdo_especifico_no_se_puede_saber | 0.000 |
| n | 403 |

Kappa con IC 95 % por error estándar asintótico (Fleiss, Cohen y Everitt, 1969). PABAK con k = 3. El acuerdo específico de una categoría es 2·n_ii / (fila_i + columna_i): el positivo es el de `merece_revision` y el negativo el de `no_merece`.

**Efecto de ancla.** La analista revisó viendo la propuesta, así que este acuerdo mide cuánto la confirmó, no el acuerdo entre dos etiquetadores independientes.

**Correcciones** (14; también en `correcciones.csv`):

| caso_id | veredicto_propuesto | veredicto_analista | categoria_propuesta | categoria_analista | comentario |
|---|---|---|---|---|---|
| C013 | merece_revision | no_merece | descarga_masiva | descarga_masiva | Corrijo a no_merece. Por la ficha sola sería merece (5.648 rutas en una carpeta con antes 0). Fuera de ficha: U59 (C156, 11:07), U49 (C295, 11:08) y U13 (C013, 11:08) bajan la misma carpeta nueva /nearby-yellow-lungfish (5.647 rutas, antes 0) en el mismo minuto del 3/11/2021. Eso es un evento del servidor (una carpeta de equipo recién compartida que sincronizan los clientes), no una decisión de cada usuario, y es la explicación benigna que pide §3. Lo que sí miraría, una sola vez, es quién compartió esa carpeta ese día; eso no es un caso de este usuario. |
| C102 | no_merece | no_merece | automatizacion | recursos_nuevos | Coincido en no_merece; corrijo solo la categoría. Tiene 5 raíces nuevas (≥ 3, la guía de recursos_nuevos), descartadas porque son archivos/carpetas que crea él mismo. C053, con el mismo patrón, quedó como recursos_nuevos. |
| C141 | no_merece | no_merece | automatizacion | recursos_nuevos | Coincido en no_merece; corrijo solo la categoría. Tiene 3 raíces nuevas (≥ 3, la guía de recursos_nuevos), descartadas porque son archivos/carpetas que crea él mismo. C053, con el mismo patrón, quedó como recursos_nuevos. El horario nocturno solo no alcanza. |
| C156 | merece_revision | no_merece | descarga_masiva | descarga_masiva | Corrijo a no_merece. Mismo razonamiento que C013. Fuera de ficha: U59 (C156, 11:07), U49 (C295, 11:08) y U13 (C013, 11:08) bajan la misma carpeta nueva /nearby-yellow-lungfish (5.647 rutas, antes 0) en el mismo minuto del 3/11/2021. Eso es un evento del servidor (una carpeta de equipo recién compartida que sincronizan los clientes), no una decisión de cada usuario, y es la explicación benigna que pide §3. Lo que sí miraría, una sola vez, es quién compartió esa carpeta ese día; eso no es un caso de este usuario. |
| C171 | no_merece | no_merece | automatizacion | descarga_masiva | Coincido en no_merece; corrijo solo la categoría. Lee 108 rutas (≥ 100 y ≥ 3 veces su p90 de 13): la regla que se evaluó y se descartó es descarga_masiva (0 rutas nuevas, carpetas conocidas). |
| C180 | no_se_puede_saber | no_merece | fallos_login | fallos_login | Corrijo a no_merece. §3: un día de solo logins es no_merece aunque no haya historia. Son 11 login_attempt sin éxito, pero con 0 login_failed y sin otras cuentas. Es el mismo patrón que C270 (39 intentos), C307 (22) y C344 (21), que quedaron como no_merece. Mantengo la categoría. |
| C211 | no_merece | no_merece | automatizacion | recursos_nuevos | Coincido en no_merece; corrijo solo la categoría. Tiene 3 raíces nuevas (≥ 3, la guía de recursos_nuevos), descartadas porque son archivos/carpetas que crea él mismo. C053, con el mismo patrón, quedó como recursos_nuevos. |
| C220 | no_merece | no_merece | automatizacion | descarga_masiva | Coincido en no_merece; corrijo solo la categoría. Lee 109 rutas, 106 nuevas, con p90 0: la regla evaluada es descarga_masiva, descartada porque es dentro de su carpeta (antes 20.963) y a ritmo de navegación. |
| C235 | no_merece | no_merece | automatizacion | recursos_nuevos | Coincido en no_merece; corrijo solo la categoría. Tiene 3 raíces nuevas (≥ 3, la guía de recursos_nuevos), descartadas porque son archivos/carpetas que crea él mismo. C053, con el mismo patrón, quedó como recursos_nuevos. |
| C263 | no_merece | no_merece | automatizacion | recursos_nuevos | Coincido en no_merece; corrijo solo la categoría. Tiene 5 raíces nuevas (≥ 3, la guía de recursos_nuevos), descartadas porque son archivos/carpetas que crea él mismo. C053, con el mismo patrón, quedó como recursos_nuevos. |
| C281 | no_merece | no_merece | automatizacion | recursos_nuevos | Coincido en no_merece; corrijo solo la categoría. Tiene 3 raíces nuevas (≥ 3, la guía de recursos_nuevos), descartadas porque son archivos/carpetas que crea él mismo. C053, con el mismo patrón, quedó como recursos_nuevos. |
| C295 | merece_revision | no_merece | descarga_masiva | descarga_masiva | Corrijo a no_merece. Mismo razonamiento que C013. Fuera de ficha: U59 (C156, 11:07), U49 (C295, 11:08) y U13 (C013, 11:08) bajan la misma carpeta nueva /nearby-yellow-lungfish (5.647 rutas, antes 0) en el mismo minuto del 3/11/2021. Eso es un evento del servidor (una carpeta de equipo recién compartida que sincronizan los clientes), no una decisión de cada usuario, y es la explicación benigna que pide §3. Lo que sí miraría, una sola vez, es quién compartió esa carpeta ese día; eso no es un caso de este usuario. |
| C366 | no_merece | no_merece | automatizacion | recursos_nuevos | Coincido en no_merece; corrijo solo la categoría. Tiene 7 raíces nuevas (≥ 3, la guía de recursos_nuevos), descartadas porque son archivos/carpetas que crea él mismo. C053, con el mismo patrón, quedó como recursos_nuevos. |
| C370 | no_merece | no_merece | automatizacion | recursos_nuevos | Coincido en no_merece; corrijo solo la categoría. Tiene 4 raíces nuevas (≥ 3, la guía de recursos_nuevos), descartadas porque son archivos/carpetas que crea él mismo. C053, con el mismo patrón, quedó como recursos_nuevos. |

## 4. Listas de errores (versión principal)

- Falsos positivos: 152 en `falsos_positivos.csv`.
- Falsos negativos: 3 en `falsos_negativos.csv`.

Cada fila tiene caso_id, usuario, fecha, estrato, categoria_final, motivo (de la propuesta) y comentario de la analista. No se interpretan acá.

## 5. Limitaciones

- **Un solo analista.** La referencia es el juicio de triage de una sola persona sobre la propuesta de un único etiquetador. No hay segundo revisor independiente ni verdad de fondo (§8 del protocolo).
- **Ancla en la propuesta.** La analista vio la etiqueta propuesta antes de decidir; confirmar cuesta menos que corregir. Tanto el acuerdo como la referencia final heredan ese sesgo.
- **Desbalance y pocos positivos.** 14 positivos sobre 403 casos. La sensibilidad y el F1 se apoyan en muy pocos casos, y sus intervalos son anchos.
- **Muestra estratificada.** Las alertas están sobrerrepresentadas (peso 1 contra 2,15 a 58,5). Sin ponderar, los números describen la muestra; para estimar la población sirve la versión ponderada, que es mucho más inestable porque depende de pocos casos con peso alto.
- **Casos agrupados por usuario.** 56 usuarios para 403 casos, y U34 aporta 58. Wilson supone casos independientes; el bootstrap por usuario y la variante sin U34 muestran cuánto pesa esa dependencia.
- **Circularidad (§8 del protocolo).** Volumen, horario y recurso nuevo son señales que el etiquetado mira y que el modelo también usa. El orden para decidir de §4 la reduce, pero no la elimina: el acuerdo con la alerta puede estar inflado en esas categorías.
- **Fuga previa (§8).** Antes de etiquetar se conocían conteos de alertas de 8 usuarios y 3 usuario-día de listas viejas.
