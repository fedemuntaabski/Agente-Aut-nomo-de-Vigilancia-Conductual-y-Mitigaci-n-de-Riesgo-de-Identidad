# Etiquetado ciego de CLUE DEV: resultado (11 al 13/11)

Protocolo: `protocolo_etiquetado.md`.

Este documento describe el etiquetado provisional. Después, la analista revisó los 403 casos: confirmó 389 y corrigió 14 (4 cambios de veredicto). Las etiquetas validadas de todas las rondas, junto con las provisionales de esta, están en `etiquetas_finales.csv` (columnas `*_provisional`). Son juicio de triage ("¿un analista abriría el caso?"), no prueba de ataque: CLUE no tiene dueño de cuenta que confirme nada.

## 1. Qué se hizo
- Muestra de **403 usuario-días** reales de CLUE DEV posteriores al corte: las **163 alertas** del default vigente (ISO + novedad, nivel alto o crítico) y **240 días sin alerta** en 4 estratos de 60, con peso conocido (representan los 5.969 días sin alerta).
- Etiquetado **a ciegas**: sin score, nivel, detector ni estrato, y con los usuarios enmascarados. Criterios escritos antes de ver casos y congelados tras un piloto de 20 días. La clave se abrió después del commit que congela las etiquetas (`228b98c`), con el SHA-256 verificado.
- Cada caso tiene veredicto, categoría, severidad, confianza, motivo y evidencia (columnas `*_provisional` de `etiquetas_finales.csv`).
- No se cambió ningún modelo, umbral ni parámetro. No se abrió HOLDOUT, GUIDE_Test, LANL 2015 ni OpTC.

## 2. Cifras (provisionales, `etiquetado/cruce.md`)

| medida | valor | IC 95 % (bootstrap por usuario) |
|---|---|---|
| Etiquetas: `merece_revision` / `no_merece` / `no_se_puede_saber` | 17 / 385 / 1 de 403 | — |
| **Precisión de alertas frente al juicio de revisión** | **14 de 162 = 8,6 %** | 3,9 % a 15,0 % |
| … alertas de origen ISO | 14 de 104 = 13,5 % | 7,6 % a 30,4 % |
| … alertas de solo novedad | **0 de 58** | el bootstrap no informa |
| … sin el usuario con más alertas (U34, 56) | 9,4 % | 3,2 % a 17,0 % |
| … solo etiquetas con confianza 2 o 3 | 8,3 % | 3,6 % a 14,9 % |
| **Días sin alerta que merecían revisión** (ponderado) | 3 casos de 240 → **1,05 %**, unos 63 días de 5.969 | 0 % a 3,8 %; 0 a 227 días |
| Consistencia propia (40 casos reetiquetados) | veredicto 40 de 40; categoría 38 de 40, kappa 0,91 | — |

Un caso `no_se_puede_saber` (C180, alerta ISO) queda fuera del denominador de la precisión.

## 3. Qué dicen, sin adornos
1. **La mayoría de las alertas son rutina a los ojos de un revisor.** 148 de 163. Lo que más alerta es ritmo de máquina que el usuario tiene siempre: 89 alertas son `automatizacion` (un goteo de `login_attempt` cada 32 s en una cuenta, el goteo de `ldap` las 24 h en otra). U34 concentra 56 alertas y solo 4 merecían revisión.
2. **Las 58 alertas que existen solo por la novedad de recurso no merecían revisión, ninguna.** Casi todas son archivos sueltos o carpetas que el propio usuario crea en su raíz. Es el dato más incómodo de este trabajo para el default actual. Salvedad honesta: el protocolo pide algo más que "recurso nuevo" para abrir un caso (§4 de `11j_`), así que parte del resultado viene del criterio; el analista puede no estar de acuerdo.
3. **Cuando ISO acierta, acierta en lo grande.** Las 14 alertas que merecían revisión son 8 descargas masivas, 3 borrados masivos y 3 exposiciones por link público. 4 de las 5 alertas de nivel crítico son la misma descarga de U34 en cuatro días (unos 56.000 archivos de carpetas que no había tocado); la quinta es rutina.
4. **Hay días sin alerta que un revisor habría querido ver, y no se sabe cuántos.** Aparecieron 3 en 240: dos exposiciones por link público sin clave sobre contenido existente (C138, C349) y una descarga de 792 archivos de una carpeta nunca tocada (C223). La estimación de 63 días depende casi entera de un solo caso que pesa 58,5; el intervalo va de 0 a 227. Sirve para decir "existen", no para decir "son tantos".
5. **Compartir hacia afuera parece el punto flojo.** De los 5 casos `comparticion_externa` que merecían revisión, 2 no tuvieron alerta; de las 9 descargas masivas, 1. Es coherente con que ISO mira volumen, horario y entropía, no el tipo de operación. Es una hipótesis con 5 casos, no una medición.

Nada de esto es una cifra de detección: no hay ataques confirmados. Mide cuánto del ruido de alertas es ruido para un revisor y si lo que queda afuera incluye cosas revisables.

## 4. Observaciones que cruzan casos (para el analista)
Cada caso se decidió solo con su ficha. Al leer aparecieron relaciones que la ficha individual no muestra; no se usaron para cambiar etiquetas ya cerradas:
- **C282 y C352 (U04):** el borrado de 13.887 archivos (C282, `merece_revision`) es sobre la carpeta que el mismo usuario había subido cuatro días antes (C352, `no_merece`). Leídos juntos, C282 parece limpieza de algo propio. Candidato claro a que el analista lo corrija.
- **C013, C156 y C295:** tres usuarios distintos bajan la misma carpeta de ~5.647 archivos el mismo día a la misma hora. Los tres quedaron `merece_revision`; juntos sugieren una carpeta recién compartida con un grupo que los clientes sincronizaron.
- **C113 y C223:** la carpeta que U27 baja entera en C223 es la que otro usuario publicó con link en C113.
- **C367 y C349 (U17):** la carpeta se crea y publica vacía en C367 (`no_merece`); en C349 se le saca la clave con 192 archivos adentro (`merece_revision`).

## 5. Limitaciones
- **Etiquetador único.** Hasta que un analista confirme, ninguna cifra de §2 debería citarse sin la palabra "provisional". El analista va a ver la etiqueta antes de decidir (decisión del autor): sesgo de anclaje hacia confirmar.
- **Sin verdad de fondo.** Seudónimos, sin contenido de archivos ni dueño de cuenta.
- **Circularidad.** Volumen, horario y recurso nuevo son lo que mira el modelo. El protocolo ordena mirar primero tipo de operación, forma de las rutas y ritmo, pero no la elimina.
- **Fuga antes del ciego.** Al planificar vi el conteo de alertas de 8 usuarios (uno con 56). Se enmascararon los usuarios y se muestrearon días sin alerta de esos mismos usuarios; aun así, un usuario con un goteo muy reconocible se identifica por su conducta.
- **Consistencia propia medida a medias.** La segunda pasada salió de la mitad de casos cuya primera etiqueta ya no tenía a la vista, pero trae un solo `merece_revision` y lo recordaba. El 40 de 40 dice que las rutinas son estables, no que los positivos lo sean.
- **Pocos positivos, concentrados.** 17 casos en 10 usuarios. Los intervalos son anchos y lo van a seguir siendo.
- **Día cerrado.** No cubre la oscilación dentro del día.
- **Dominio nube.** Nada de esto se traslada al agente de host.
- **DEV ya se usó para elegir el default.** Sirve para describir, no para confirmar.
- **Cinco desvíos del plan** (piloto con días previos al corte, severidad 0, usuarios `low_activity`, muestra de consistencia, script del paquete).

## 6. Archivos
| qué | dónde |
|---|---|
| Etiquetas (provisionales y finales) | `etiquetas_finales.csv` |
| Segunda pasada de consistencia | `etiquetado/consistencia_r2.csv` |
| Clave (alerta, origen, estrato, peso) | `etiquetado/clave.csv` |
| Cruce | `etiquetado/cruce.md` |
| Scripts | `scripts/etiquetado/` (`muestra`, `fichas`, `consistencia`, `cruzar`, `paquete`) |
| Fichas, página y zip (no versionados) | `data/sandbox/20261111/etiquetado/` (`fichas/`, `revision.html`, `LEEME_analista.md`, `paquete_analista.zip`) |

## 7. Qué sigue
Mandarle `paquete_analista.zip` a un analista. Cuando vuelva la planilla, recalcular el cruce con `scripts/etiquetado/cruzar.py`.
