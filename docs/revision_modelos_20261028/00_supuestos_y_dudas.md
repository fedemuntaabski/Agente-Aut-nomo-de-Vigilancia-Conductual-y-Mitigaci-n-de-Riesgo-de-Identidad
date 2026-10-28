# Supuestos y dudas abiertas

Se tomaron estos supuestos para no frenar el trabajo. Si alguno es incorrecto, cambia lo indicado.

## Supuestos

| # | supuesto | por qué | qué cambia si es falso |
|---|---|---|---|
| S-1 | El "otro dataset que todavía no integraste" es **DARPA OpTC** (eCAR del rango AIA-501-525, ya en `data/Dataset/Ecar_beningno` y `Ecar_evaluacion`) | Es el único dataset nuevo en el repo; hoy solo se usa para evaluar (piloto de transferencia), nunca para entrenar | `08_datasets_reales.md` y las fases F3-F4 de `10_plan_goal.md` |
| S-2 | "No sintético" = **solo etiquetas de ataques humanos reales** (red team, masqueraders voluntarios). S1, S2 y S3 del benchmark pasan a "ensayo de sensibilidad" y salen de las métricas principales | Es la lectura más estricta de "no sean sintéticos en ningún momento". S2 (ráfagas inyectadas) y S3 (horario reubicado) son sintéticos sin discusión; S1 usa eventos reales pero la etiqueta "ataque" es construida | `02_metricas_antes_despues.md`; si S1 cuenta como válido, hay una métrica real-ish de sustitución de cuenta ya disponible |
| S-3 | Datasets con ataques **guionados pero ejecutados por humanos reales** (RUU, TWOS, red team de OpTC) cuentan como no sintéticos | La actividad y la telemetría son reales; lo que está guionado es la intención, como en cualquier ejercicio de red team | `08_datasets_reales.md` (quedarían solo OpTC y LANL) |
| S-4 | Esta tanda es **solo documental**; los experimentos corren después con `/goal` | Varias fases necesitan horas de cómputo y descargas | — |
| S-5 | Los modelos de producción (v1) siguen congelados | CLAUDE.md, "Estado final de los modelos" | — |

## Respuestas del autor (2026-10-28)

- **Dataset nuevo = OpTC** (confirma S-1).
- **Se pueden bajar más días y rangos de hosts** (resuelve la duda 3).
- **Tercer modelo: decide la revisión** si suma o reemplaza al LSTM → decisión en `01_decisiones.md` (P-04) y `06_tercer_modelo_alternativas.md`.
- Sobre "OpTC no es sintético": la **telemetría** es real (500 hosts Windows instrumentados, eCAR) y los **ataques** los ejecutó un red team humano. Matiz a declarar en la tesis: el origen de la actividad **benigna** de fondo no está documentado en una fuente primaria (puede incluir emulación de usuarios automatizada) [no verificado, ver `Datasets reales complementarios a CLUE-LDS.md`]. No hay inyección de eventos ni etiquetas fabricadas: cumple la regla.

## Respuestas a las dos preguntas del autor (2026-10-28)

**¿S1 (swap de eventos reales) cuenta como real?** Sí, con un matiz. Todos los eventos son reales: el día "atacado" son días verdaderos de otra persona, sin eventos ni horarios fabricados. Lo construido es la *situación*: nadie tomó la cuenta de verdad, se reemplazó la historia. Es el método estándar de la literatura de masquerade (Schonlau et al. 2001 hace lo mismo con comandos de otros usuarios) y el que proponen los autores de CLUE-LDS. **Se adopta el criterio del autor: S1 cuenta como métrica con datos reales**, rotulada "masquerade por intercambio de historiales reales". **S2 y S3 siguen fuera**, porque fabrican eventos (ráfagas) o los mueven de hora. Con esto, S1 pasa a ser la métrica principal en CLUE (ver `12_resultados_markov.md`).

**¿Para qué sirven dos modelos (CLUE y Windows)?**
- El agente que corre en producción ve **telemetría de host Windows**, no la nube de CLUE. Hoy el modelo que decide en producción está entrenado en otro dominio. En OpTC marca como alto riesgo al 75 % de los días normales: un SOC real lo apagaría.
- Las variables cuentan eventos en valores absolutos. Un usuario de Windows genera miles de eventos por día y uno de CLUE, decenas. Un único modelo entrenado con las dos mezclas aprende "Windows = muchos eventos" y nada útil sobre cada usuario.
- Con dos modelos, el de CLUE sigue sosteniendo las métricas de la tesis (datos reales de 5 años) y el de Windows es el que tiene sentido para el agente, con métricas reales del red team de OpTC.
- **Alternativa de un solo modelo** (preferible si funciona) [I]: modelos que comparan a cada usuario **contra sí mismo**, como el Markov en línea, son casi independientes de la escala del dominio. Si el `/goal` muestra que el Markov en línea más un ISO con variables por tasa funcionan en los dos dominios con el mismo código, alcanza con **un modelo y dos calibraciones** (umbrales por dominio). Se decide con datos en el `/goal` (F4).

## Dudas que siguen abiertas

1. ¿Hay fecha límite nueva? La defensa del 27/10 ya pasó; este plan asume margen de semanas.
2. ¿Vale la pena pedir RUU (acuerdo de uso firmado) y escribir a los autores de TWOS? Son los únicos con masquerade humano.
3. (Resuelta con autorización general del autor, 28/10: la decide el `/goal` con datos, ver arriba.)
