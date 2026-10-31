# ISO de host, candidato en sandbox (F7 del noveno `/goal`)

Protocolo `11i_`, enmienda 1. P-86. Script `g9/f7_iso_host.py`, salida `f7_iso_host.json`. Exploratorio. Sin promover, artefactos sin tocar. Cifras [V].

## Veredicto
**Limitación grave.** Sobre datos de host, el ISO de CLUE alerta 13 veces más que un ISO entrenado en host, y su orden no se relaciona con el de ese ISO. **El ISO entrenado en CLUE no está calibrado para un host Windows.**

LANL 2017, 4 tipos del agente. Train días 1-20, 145.715 usuario-días. Evaluación días 21-30, 77.059 usuario-días, 10.999 usuarios. Umbral: cuantil 0,95 del train de cada modelo.

| modelo | FPR ≥ umbral | alertas por día | top 5 | variables dominantes (Spearman) |
|---|---|---|---|---|
| **ISO de CLUE** | **53,66 %** | 4.135 | 0,1 % | `n_events` +0,98, `n_login_events` +0,97 |
| ISO host | 4,13 % | 318,5 | 1,6 % | `n_distinct_types` −0,58, `type_entropy` −0,38 |
| ECOD | 4,59 % | 353,5 | 1,4 % | `n_distinct_types` −0,58, `type_entropy` −0,35 |

Spearman entre rankings: CLUE con host −0,15, CLUE con ECOD −0,23, host con ECOD 0,96. `predict` de CLUE marca anómalo el 38,65 % de los días.

## Lectura
- **Razón 12,99, sobre el límite de 2.** El ISO de CLUE mide casi solo volumen: un usuario de LANL hace mucho más que uno de la nube de archivos.
- Host y ECOD coinciden: el resultado no depende del método, sino del dominio de entrenamiento.
- Con Markov fuera, el ISO es el único detector de score: el default depende más de él. La cifra de oscilación y FPR de CLUE no dice nada sobre el agente.
- **Cuánto se traslada al agente:** no se sabe. El agente no ve lo mismo que LANL: observa un usuario, por sondeo, con tope de eventos por minuto. LANL registra todo el Windows de una red real. El sesgo es de esperar [I]; su tamaño, no.

## Limitaciones
Hora = `Time` módulo 86.400, UTC supuesta. País constante, archivos 0. Sin decaimiento ni blend: compara modelos, no el nivel. Sin etiquetas.

**Se declara, no se corrige:** promover un ISO de host requiere telemetría propia (P-83) y es decisión del autor. Es el argumento más fuerte para hacerlo.
