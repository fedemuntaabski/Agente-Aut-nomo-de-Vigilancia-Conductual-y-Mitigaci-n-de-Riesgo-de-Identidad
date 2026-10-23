# Borrador de sección para el informe: transferencia a telemetría de host real (OpTC)

*(Borrador en Markdown para pasar a LaTeX; no se editó el repositorio del informe. Cifras de `docs/analysis/piloto_optc_20261023.md`.)*

## Pregunta
¿Los modelos vigentes, entrenados con los logs de colaboración cloud de CLUE-LDS, distinguen un ataque humano real en telemetría de host de Windows, sin reentrenar? Y, si no, ¿la brecha se explica por la escala del volumen de eventos, o por la semántica?

## Datos
DARPA Operationally Transparent Cyber (OpTC), dominio público: rango de hosts AIA-501-525 (25 hosts), telemetría eCAR. Día de ataque: 24/09/2019 (Day 2 del ground truth del red team); benigno: cuatro archivos de pocas horas de los días 19 a 22/09. Positivos: las cuentas `bantonio` (víctima del phishing), `sysadmin` (cuenta usada en el RDP del atacante) y `administrator` en SysClient0501 el 24/09: 3 de 163 usuario-días. Referencia: *Operationally Transparent Cyber (OpTC)*, DARPA, IEEE DataPort, doi:10.21227/edq8-nk52.

## Método
Los eventos eCAR se traducen al vocabulario de CLUE-LDS con la misma tabla que usa el agente (creación/escritura/renombrado/borrado de archivo, inicio/fin de proceso, conexión saliente, inicio/cierre de sesión); se descartan lecturas de archivo, cuentas de sistema y procesos de la denylist del agente, y no se reentrena nada. Se puntúa con el código de producción (agregado usuario-día para IsolationForest, chunks de 50 eventos para el LSTM, híbrido con decay y regla de piso). La integridad de los nueve artefactos del modelo se verificó con SHA-256 antes y después de cada corrida.

Se probaron cuatro controles sobre los mismos usuario-días: (A) deduplicar escrituras por (usuario, archivo, minuto) y flujos por (usuario, pid, destino, puerto, minuto) para acercar el volumen a la tasa del agente; (B) comparar el día de ataque contra los otros días del mismo usuario con la lógica del baseline personal (Welford, n ≥ 2, RMS de z-scores); (N) normalizar los conteos por horas activas; y la combinación A+B.

## Resultados
| Condición | Mediana de eventos por usuario-día (negativos) | FPR nivel ≥ alto | `bantonio` 24/09: híbrido (nivel) | Percentil de `bantonio` |
|---|---|---|---|---|
| Base | 3.780 | 75,0 % | 68,6 (alto) | 96,9 |
| A (volumen) | 2.052 | 56,9 % | 69,8 (alto) | 95,0 |
| Base + normalizado por hora activa | 3.813 | 86,3 % | 68,6 (alto) | 96,9 |
| A + normalizado | 2.136 | 66,9 % | 69,8 (alto) | 95,0 |

Control B (solo `bantonio` es evaluable: los otros dos positivos no tienen más días benignos): puntaje personal 77,8 el 24/09 frente a 96,6 el 22/09 y 61,0 el 23/09, en el percentil 56 de los 159 negativos con línea base (con A: 78,7, percentil 55). El día de ataque no es el de mayor volumen (14.384 eventos frente a 59.349 y 32.277 de los días 22 y 23).

## Lectura
Reducir el volumen baja los falsos positivos (de 75 % a 57 %) pero no vuelve distinguible al usuario atacado, que sigue en nivel alto con el mismo puntaje que sus días benignos. Compararlo contra su propia historia tampoco lo separa, y normalizar la cobertura empeora la tasa de falsos positivos. La brecha no es solo de escala: con el feature set y el entrenamiento actuales, un modelo aprendido en logs cloud no transfiere a la telemetría de host sin reentrenar. No se ajustaron umbrales ni variables para mejorar el resultado.

## Limitaciones
Tres positivos en un host y un día: no hay ROC ni recall, y es una prueba de transferencia, no una medida de eficacia. Ataque externo con cuenta comprometida, no insider, y solo la primera etapa de la intrusión. Los archivos benignos son trozos de pocas horas, no días completos, y el 25/09 de `bantonio` es posterior al ataque (con la línea base sin ese día, el puntaje personal baja a 71,5). La deduplicación es una aproximación al comportamiento del agente, que sondea por diferencias. El control B depende de entre 4 y 5 días de historia de un único usuario.
