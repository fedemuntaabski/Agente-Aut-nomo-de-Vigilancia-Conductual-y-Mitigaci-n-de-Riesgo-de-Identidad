# Investigación para el noveno `/goal` (31/10)

Sin medición. Base del plan `65_`. Las decisiones del autor están en `01_` (P-80 a P-88). Revisión del repo y búsqueda web del 31/10. [V] = comprobado en el código o en la fuente. [I] = lectura propia.

## 1. Qué detecta el agente, y qué se pierde
Evento → tipo traducido a CLUE → campos en `params`. Lo que usa la API:

| señal del host | tipo | `params` | ¿lo usa la novedad? | problema |
|---|---|---|---|---|
| archivo creado, modificado, renombrado, borrado | `file_*` | `file` (solo nombre) | `carpeta` | **Siempre da `carpeta:.`**: el nombre no trae carpeta (`collectors.py:152`, `novedad_service.py:74`). En el agente esa clase no actúa [V] |
| proceso iniciado o terminado | `app_enabled`, `app_disabled` | `process` | `proceso` | sin proceso padre, aunque LANL 2017 trae `ParentProcessName`. Ningún script lo usó [V] |
| conexión saliente | `public_share_accessed` | `pid`, `ip_remota`, `puerto_remoto` | `destino` por IP exacta | `pid` sin nombre: no hay proceso→destino. El puerto solo se muestra (`hybrid_service.py:228`). Una IP de CDN que rota cuenta como destino nuevo [I] |
| inicio y fin del agente | `login_successful`, `logout_occured` | — | no | no es un login del usuario |

No se capturan: lecturas de archivo, línea de comandos ni subcarpetas (solo primer nivel).

**Consecuencia:** ISO ve conteos de vocabulario CLUE y Markov ve 9 tipos. La novedad es el único detector que usa de qué recurso se trata, y una de sus tres clases está muerta en el agente.

## 2. Estado de los modelos y qué evidencia queda
Con LANL 2015 fuera (P-80) cambia la lectura de todo lo medido:

| detector | evidencia que queda | se pierde | juicio |
|---|---|---|---|
| Isolation Forest | FPR en CLUE; entrenado en otro dominio | AUC 0,77 contra red team | sin evidencia propia de detección |
| Markov | prueba de orden; FPR; **causa 177 de 189 días transitorios** (`52_`) | el "0 aciertos" y el AUC 0,606 | **el peor:** cuesta oscilación y no tiene evidencia a favor |
| Novedad | FPR en CLUE y LANL 2017; respaldo de la literatura | recall 0,12 → 0,35 | se mantiene por cobertura de otro eje, no por cifras propias |

GUIDE (`60_`) sigue en pie y es la única cifra confirmatoria: acumular detectores distintos por cuenta. **El sistema no lo implementa.**

## 3. ¿Hacen falta más datasets?
**Para entrenar y medir FPR, no.** LANL 2017 cubre host Windows real; de los 38 GB se usaron pocas columnas.

**Para medir detección, no existe qué sumar.** Búsqueda del 31/10: Windows-APT 2025 y [arXiv 2606.18190](https://arxiv.org/html/2606.18190v1) son emulaciones de laboratorio; el estudio de [989 cuentas comprometidas](https://arxiv.org/pdf/2007.14030) no publica datos conocidos; CERT es sintético. Coincide con `24_` y `56_`.

| dataset | uso admitido | límite |
|---|---|---|
| CLUE DEV | FPR, carga, oscilación | 6.132 usuario-días ya muy mirados |
| LANL 2017 días 1-30 | desarrollo host, FPR | sin ataques |
| LANL 2017 días 31-90 | una pasada de FPR, rotulada como reuso (P-82) | sin ataques |
| GUIDE Train | etiquetas reales para acumulación, exploratorio | otro producto; no sirve para ISO ni novedad |
| LANL 2017 netflow | sin descargar | sin etiquetas ni proceso: no aporta [I] |
| **fuera:** LANL 2015, GUIDE_Test, HOLDOUT CLUE, OpTC, sintéticos | | |

**Sin LANL 2015 no hay recall medible en ningún dato propio.** El pedido de "más recall" (P-84) se traduce en cobertura: FPR y carga controladas, y señales que hoy no llegan. Cobertura no es recall.

## 4. Qué dice la literatura
| hallazgo | fuente | aplicación |
|---|---|---|
| Los pares ayudan: una cuenta se modela con factores de usuario y máquina, sin grupos fijos | [Turcotte et al. 2016](https://spiral.imperial.ac.uk/entities/publication/8dce83ce-c98e-43f7-bc02-c401c707df8f), [Passino et al. 2022](https://arxiv.org/pdf/2001.09456) | novedad con popularidad y co-acceso. Passino nota que la probabilidad de enlace depende casi del grado: un conteo por recurso es una primera versión razonable [I] |
| Primer login usuario→equipo como línea base | [Bowman et al. 2020](https://www2.seas.gwu.edu/~howie/publications/CyberGraph-RAID20.pdf), [arXiv 2208.13524](https://arxiv.org/pdf/2208.13524) | respalda la novedad sin cifras propias |
| Sobre una evaluación justa, AP de 0,00-0,09 en detectores de grafos publicados con hasta 32,27 | [Larroche 2026](https://arxiv.org/abs/2607.29390) | la precisión baja es del problema, no solo nuestra. Motivó P-80 |
| Combinar módulos de riesgo: AUROC 0,92 contra 0,72 por severidad | [Uetz et al. 2026](https://arxiv.org/abs/2609.02465), preprint, solo el resumen; origen de sus datasets sin verificar | coincide con GUIDE, en favor de la cola por cuenta |
| Combinar p-valores: la elección del método depende del tipo de señal | [Heard y Rubin-Delanchy 2018](https://arxiv.org/abs/1707.06897) | descartado por ahora (`65_`, fuera de alcance) |
| p-valores conformales dependientes: BH vale, Fisher no | [Bates et al. 2023](https://arxiv.org/pdf/2104.08279), desde resúmenes | misma razón |
| Ningún detector tabular gana siempre | [ADBench](https://arxiv.org/pdf/2206.09426) | ECOD contra ISO es empírico; ya era redundante (`13_`) |
| Rareza de proceso y de par padre→hijo en productos reales | [Elastic](https://www.elastic.co/guide/en/security/8.19/prebuilt-rule-8-4-3-anomalous-process-for-a-windows-population.html); sin evaluación independiente publicada | respalda probar padre→hijo; no da cifras |

## 5. Hipótesis para probar
1. **Sacar Markov** baja la oscilación sin subir la FPR y libera presupuesto de alertas.
2. **Popularidad:** primer acceso a algo raro en la población genera menos FP que un primer acceso común. Riesgo: un atacante sobre un recurso común queda más abajo; por eso no va al default.
3. **Padre→hijo** agrega una clase de novedad de host con FPR razonable.
4. **Cola por cuenta** lleva al producto el único resultado confirmado.
5. **ISO de host** muestra cuánto se equivoca el ISO de CLUE en datos de host.
