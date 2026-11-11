# Protocolo de etiquetado ciego de CLUE DEV (11/11)

Plan `76_`. Reemplaza a `48b_` (nunca ejecutado). Escrito **antes de ver ningún caso**. Se congela con commit después del piloto (§9); todo cambio posterior va como enmienda fechada en §10.

## 1. Qué se etiqueta
Un **usuario-día** real de CLUE DEV posterior al corte (día UTC, como lo puntúa el modelo). La pregunta es una sola:

> Con esta ficha delante, ¿un analista SOC razonable abriría el caso para mirarlo?

No se pregunta si hubo un ataque: CLUE no tiene dueño de cuenta que lo confirme. La etiqueta es juicio de triage.

## 2. Qué veo y qué no
**Veo:** `caso_id`, usuario enmascarado (`U01`…`U63`), fecha, y la ficha: eventos del día, línea base propia, desvíos y días vecinos. Horas en Europe/Vienna.

**No veo, hasta congelar:** score, nivel, detector, estrato, peso, ni el nombre real del usuario. No abro `clave.csv`, `mapa_uid.csv`, `scores_*.parquet` ni salidas de `/goal` anteriores.

**No hay cupo.** No busco ninguna proporción de `merece_revision`. Sé que 163 de los ~403 casos fueron alerta del modelo; eso no entra en ninguna decisión: cada caso se decide solo con su ficha y estas reglas.

## 3. Veredicto
| valor | cuándo |
|---|---|
| `merece_revision` | Hay al menos una **señal concreta** (§4) que se aparta de la línea base propia del usuario, o es riesgosa por sí misma, **y** la ficha no trae una explicación benigna evidente. |
| `no_merece` | Rutina, o desvío con explicación benigna a la vista: continúa el trabajo de días vecinos, es el ritmo habitual de su cliente de sincronización, es trabajo normal en una carpeta propia. |
| `no_se_puede_saber` | Menos de 5 días activos de historia previa, o la decisión depende de algo que la ficha no puede traer (contenido del archivo, quién es el destinatario). No es salida de emergencia: con historia suficiente y duda entre los otros dos, se elige uno y se baja `confianza`. |

"Raro" no alcanza. Un día con más eventos que nunca, pero de los mismos tipos, en las mismas carpetas y al mismo ritmo, es `no_merece`.

## 4. Señales por categoría
Los números son guías fijadas de antemano, no umbrales duros: lo que decide es la señal respecto de la línea base propia. `p90` y `mediana` son los de los 30 días activos previos.

| categoría | merece revisión si | no merece si |
|---|---|---|
| `descarga_masiva` | Lectura (`file_accessed`) de ≥ 100 rutas distintas y ≥ 3 veces su p90, que barre carpetas no habituales o un árbol entero. | Mismo volumen sobre sus carpetas de siempre, al ritmo de su cliente de sincronización. |
| `borrado_masivo` | ≥ 50 borrados (`file_deleted`, `deleted_from_trashbin`) y ≥ 3 veces su p90. Más grave si después vacía la papelera o toca carpetas compartidas. | Limpieza chica, o borrados que acompañan un renombrado o una reorganización visible. |
| `comparticion_externa` | Link público o por mail sobre una carpeta raíz o de primer nivel; ≥ 5 links en el día en alguien que casi nunca comparte; sacar la contraseña de un link; dar edición pública. | Un link aislado en alguien que comparte seguido; poner contraseña o vencimiento (endurece). |
| `permisos_admin` | Altas o bajas de usuarios, cambios de grupo, cuota, contraseña o mail de otros, activar o desactivar apps, en alguien **sin historia** de esas operaciones, o en ráfaga. | Misma operación ya vista en su historia, en cantidad parecida. |
| `fallos_login` | ≥ 10 `login_failed` y ≥ 3 veces su p90; o fallos seguidos de un éxito y actividad distinta de la habitual; o intentos contra otras cuentas. | Pocos fallos sueltos; el goteo que ese usuario tiene todos los días. |
| `horario_atipico` | Actividad no trivial en horas donde tiene < 2 % de su historia, **junto con** otra señal de esta tabla. | Solo el horario, con la actividad de siempre. Se anota la categoría y el veredicto es `no_merece`. |
| `recursos_nuevos` | ≥ 3 carpetas raíz nunca vistas, o ≥ 50 rutas en árboles nuevos con lectura amplia. | Una carpeta nueva donde crea y escribe: proyecto nuevo. |
| `volumen_atipico` | ≥ 5 veces su p90 **y** cambia la composición (tipos o carpetas). | Solo más de lo mismo. |
| `automatizacion` | Ritmo de máquina (ráfagas sostenidas, periodicidad) que **aparece por primera vez** y toca mucho. | El ritmo de máquina que ese usuario tiene siempre. Describe; no alcanza sola. |
| `ninguna` | — | Nada de lo anterior. |

**Combinación.** Una señal fuerte alcanza. Dos señales débiles de categorías distintas (por ejemplo horario + recursos nuevos) también, con severidad 1 o 2. `categoria` es la principal; `categoria_2` la segunda si la hay.

**Orden para decidir.** Primero lo que el modelo no ve: tipo de operación, amplitud y forma de las rutas, ritmo, secuencia. Después volumen y horario. Así la etiqueta no copia las variables de ISO (volumen, horario, entropía) ni la novedad de recurso.

## 5. Severidad y confianza
- `severidad`: 0 si no es `merece_revision`. 1 = mirar cuando haya tiempo. 2 = mirar en el día. 3 = urgente: posible exfiltración, destrucción o toma de cuenta en curso.
- `confianza`: 1 = podría caer del otro lado; 2 = razonable; 3 = un segundo analista diría lo mismo.

## 6. Qué escribo por caso
`caso_id, veredicto, categoria, categoria_2, severidad, confianza, motivo, evidencia`. `motivo`: una o dos líneas. `evidencia`: cifras o eventos de la ficha que sostienen el veredicto, de modo que el analista pueda comprobarlo sin releer todo.

## 7. Procedimiento
1. Lotes de 20. Antes de cada lote releo §3, §4 y los casos ancla.
2. Leo la ficha entera antes de decidir.
3. Guardo el lote en `etiquetas_claude.csv` al terminarlo. No vuelvo sobre lotes cerrados.
4. Al final, 40 casos al azar se reetiquetan sin ver la primera etiqueta: kappa conmigo mismo. Se reporta; no se corrige nada.
5. Commit de congelado. Recién ahí se abre la clave.

## 8. Limitaciones declaradas
- **Fuga:** antes de este protocolo vi el conteo de alertas de 8 usuarios (uno concentra 56) y 3 usuario-día de una lista vieja de alertas de otros detectores. Mitigación: uid enmascarados y días sin alerta de esos mismos usuarios en la muestra.
- **Circularidad:** volumen, horario y recurso nuevo son lo que mira el modelo. Mitigación: §4, orden para decidir. No se elimina.
- **Etiquetador único, y es un LLM.** Hasta que el analista confirme, todo es provisional. El analista ve mi etiqueta: sesgo de anclaje, aceptado por el autor.
- **Sin verdad de fondo.** Seudónimos, sin contenido ni dueño.
- **Día cerrado.** No cubre la oscilación dentro del día.
- **Dominio nube.** No se transfiere al agente de host.

## 9. Casos ancla (del piloto)
Se completa en F3, con días **fuera** de la muestra.

## 10. Enmiendas
Ninguna.
