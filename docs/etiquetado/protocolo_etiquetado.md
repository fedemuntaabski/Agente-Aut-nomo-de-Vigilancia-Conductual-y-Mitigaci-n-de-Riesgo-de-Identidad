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
| `no_se_puede_saber` | Menos de 5 días activos de historia previa **y** actividad que solo se puede juzgar contra una línea base; o la decisión depende de algo que la ficha no puede traer (contenido del archivo, quién es el destinatario). Un día trivial (solo logins, o menos de 10 eventos sin operaciones sensibles) es `no_merece` aunque no haya historia. No es salida de emergencia: con historia suficiente y duda entre los otros dos, se elige uno y se baja `confianza`. |

"Raro" no alcanza. Un día con más eventos que nunca, pero de los mismos tipos, en las mismas carpetas y al mismo ritmo, es `no_merece`.

**Prueba del vistazo (piloto).** Si con la ficha delante el analista lo descarta como rutina en medio minuto, es `no_merece`: una alerta sobre ese día habría sido ruido. `merece_revision` es para lo que la ficha no deja cerrar sin preguntar algo más.

## 4. Señales por categoría
Los números son guías fijadas de antemano, no umbrales duros: lo que decide es la señal respecto de la línea base propia. `p90` y `mediana` son los de los 30 días activos previos.

| categoría | merece revisión si | no merece si |
|---|---|---|
| `descarga_masiva` | Lectura (`file_accessed`) de ≥ 100 rutas distintas y ≥ 3 veces su p90 que, además: entra en carpetas que nunca tocó ("antes 0", ≥ 500 rutas ahí), **o** es su primera barrida (máximo histórico de lecturas menor que la mitad de este día, con ≥ 1.000 rutas), **o** supera el doble de su máximo histórico. | Relectura a ritmo de cliente de sincronización de carpetas que ya tenía ("antes" alto, pocas rutas nuevas) en alguien con barridas previas parecidas. También contenido nuevo dentro de una carpeta que ya era suya. |
| `borrado_masivo` | ≥ 50 borrados (`file_deleted`, `deleted_from_trashbin`) y ≥ 3 veces su p90. Más grave si después vacía la papelera o toca carpetas compartidas. | Limpieza chica, o borrados que acompañan un renombrado o una reorganización visible. |
| `comparticion_externa` | Link público (`shareType=3`) o por mail (`4`) sobre una carpeta con **≥ 100 rutas previas** conocidas; ≥ 5 carpetas distintas compartidas hacia afuera en el día en alguien con p90 0; sacar la contraseña de un link; edición pública (`permissions` ≥ 15) sobre contenido que ya existía (≥ 20 rutas previas). | Link, aun con edición, sobre una carpeta creada ese día o casi vacía y con vencimiento: en esta organización es la forma normal de pasar archivos (4 de 20 días del piloto). Compartir con un usuario o grupo interno. Crear y borrar el mismo link varias veces seguidas (prueba de interfaz). |
| `permisos_admin` | Altas o bajas de usuarios, cambios de grupo, cuota, contraseña o mail de otros, activar o desactivar apps, en alguien **sin historia** de esas operaciones, o en ráfaga. | Misma operación ya vista en su historia, en cantidad parecida. |
| `fallos_login` | ≥ 10 `login_failed` y ≥ 3 veces su p90; o fallos seguidos de un éxito y actividad distinta de la habitual; o intentos contra otras cuentas. | Pocos fallos sueltos; el goteo que ese usuario tiene todos los días. |
| `horario_atipico` | Actividad no trivial en horas donde tiene < 2 % de su historia, **junto con** otra señal de esta tabla. | Solo el horario, con la actividad de siempre. Se anota la categoría y el veredicto es `no_merece`. |
| `recursos_nuevos` | ≥ 3 carpetas raíz nunca vistas, o ≥ 50 rutas en árboles nuevos con lectura amplia. | Una carpeta nueva donde crea y escribe: proyecto nuevo. |
| `volumen_atipico` | ≥ 5 veces su p90 **y** la composición cambia hacia operaciones de riesgo (lectura amplia de lo ajeno, borrado, compartir, administración). | Solo más de lo mismo. Subida masiva de archivos nuevos a una carpeta propia nueva, aunque borre parte de lo que acaba de subir. |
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
Piloto del 11/11: 20 días **previos al corte** (fuera del universo evaluado), 10 al azar y 10 entre los de más volumen u operaciones sensibles, de 14 usuarios. Fichas en `data/sandbox/20261111/etiquetado/fichas_piloto/`. Los 20 quedaron `no_merece`; no se buscó otra proporción.

| ancla | qué se ve | veredicto | categoría | confianza |
|---|---|---|---|---|
| A1 (P02, P05, P13) | Solo logins, 2 a 6 eventos | `no_merece` | `ninguna` | 3 |
| A2 (P04, P08, P09, P12) | Ritmo de máquina que el usuario tiene siempre: `admin_settings_changed` de `ldap` cada ~5 min; un `login_attempt` cada 12 min las 24 h; lectura de un mismo archivo cada 300 s | `no_merece` | `automatizacion` | 3 |
| A3 (P01, P07, P14, P16) | 2.000 a 15.000 lecturas en una hora, cientos por minuto, sobre carpetas con "antes" de miles y menos de 15 % de rutas nuevas; ya tuvo barridas del mismo orden | `no_merece` | `descarga_masiva` | 2 (1 si es récord por poco) |
| A4 (P17) | 7.000 lecturas, 95 % rutas nuevas, todas dentro de una carpeta que ya era el 19 % de su historia | `no_merece` | `descarga_masiva` | 2 |
| A5 (P10, P18) | Subida de 750 a 17.000 archivos nuevos a una carpeta creada o renombrada ese día; borrados solo dentro de ese árbol nuevo | `no_merece` | `volumen_atipico` | 2 |
| A6 (P03, P11, P15, P18, P19) | `shared_link` con vencimiento y después `permissions=15` sobre una carpeta con 0 a 41 rutas previas; a veces creado y borrado varias veces en un minuto | `no_merece` | `comparticion_externa` | 2 |
| A7 (P06, P20) | Trabajo normal en sus carpetas, pocos eventos | `no_merece` | `ninguna` | 3 |

**Cambios al protocolo por el piloto** (antes de congelar, sin haber visto ningún caso de la muestra): prueba del vistazo en §3; filas `descarga_masiva`, `comparticion_externa` y `volumen_atipico` de §4 precisadas. La versión anterior está en el commit `21e9231`.

**Cambios a la ficha por el piloto:** historia previa de cada carpeta tocada ("antes N"), columna "días previos con igual o más", rutas previas bajo la carpeta compartida, operaciones repetidas en una línea, ritmo de cada racha.

## 10. Enmiendas
**Enmienda 1 (11/11, 15:35), solo de ficha.** Con 3 casos leídos (C001 a C003) y ninguno anotado: la ficha no decía cuántas veces el usuario había hecho antes cada operación sensible del día (compartir, sacar la clave de un link), y sin eso la fila `comparticion_externa` no se puede aplicar contra la línea base propia. Se agrega una línea "En su historia previa (veces / días)" por tipo. Los criterios no cambian. Las 403 fichas se regeneran; C001 a C003 se releen.

**Enmienda 2 (11/11, caso C116), aclaración de criterio.** La fila `descarga_masiva` dice que no merece revisión el "contenido nuevo dentro de una carpeta que ya era suya". Aparece un caso que la regla no previó: una barrida que dura varios días seguidos, donde al cuarto día la carpeta figura con miles de accesos previos solo porque los hizo la misma barrida el día anterior. Se aclara: **una carpeta cuenta como "ya suya" si su historia es anterior al episodio; si la historia viene de los días vecinos de la misma barrida, el día se juzga como parte del episodio.** Se escribe sin conocer score ni alerta de ningún caso. Casos ya anotados a los que podría aplicar: ninguno (C106 es el primer día de ese episodio y ya quedó `merece_revision` por la regla original). No se reetiqueta nada.
