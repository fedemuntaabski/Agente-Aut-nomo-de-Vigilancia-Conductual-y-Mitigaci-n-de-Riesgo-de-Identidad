# Resumen sesión 2026-09-09 — 3 tareas independientes

Documentación + 1 diagnóstico read-only. Sin cambios a lógica de scoring/agente. Nada comiteado
(pendiente de que el autor decida qué comitear y cómo separarlo).

## Tarea 1 — CLAUDE.md: confirmación Monte Carlo del sesgo RMS

**Archivo tocado**: `CLAUDE.md`, bullet "Sesgo estructural del RMS de z-scores en
`personal_risk_percentile`" (línea 63).

El bullet ya documentaba el hallazgo completo (5 sesiones previas, 5 variantes evaluadas, decisión
final del 04/09/2026: sostener statu quo, no rediseñar). Se agregó una oración de cierre citando la
evidencia nueva del pedido: simulación Monte Carlo (sesión 2026-09-09, sin script comiteado) sobre
usuarios sintéticos con historial maduro y comportamiento típico — mediana de
`personal_risk_percentile` ~66/100, no cerca de 50 (neutro). Misma conclusión que la evidencia real
ya documentada, ahora confirmada por una vía independiente. No cambia la decisión ya tomada.

**Resultado**: hecho. Diff mínimo, una oración agregada al final del bullet existente.

## Tarea 2 — RF-19: sacar "anonimizada" del texto formal

**Archivo tocado**: `docs/general/requerimientos_funcionales_50porciento.md`, línea 307 (bloque
HU-09).

La fila de la tabla RF-19 (línea ~87) ya había sido corregida en una sesión anterior — ya incluye
una nota explicando por qué se retiró "anonimizados" (la anonimización protegía la integridad del
dataset CLUE-LDS, real y ya seudonimizado, no es un requisito para eventos reales de producción). El texto viejo
sobrevivía sin embargo en el criterio de aceptación Gherkin de HU-09:

> Antes: "...entonces se recopilan los eventos acumulados desde el último entrenamiento **de forma
> anonimizada**."
>
> Después: "...entonces se recopilan los eventos acumulados desde el último entrenamiento."

**Resultado**: hecho. Ahora la tabla RF-19 y el criterio de aceptación de HU-09 quedan consistentes
entre sí. No se tocó numeración, prioridad, caso de uso ni el resto del bloque HU-09.

## Tarea 3 — Diagnóstico: ¿la denylist de CU-04 resuelve el ruido de fondo?

**Veredicto: sigue siendo un problema real — no hace falta ninguna acción adicional urgente, pero
la limitación no está resuelta y conviene que quede así documentado (ya lo está, parcialmente, en
`CLAUDE.md:60`).**

### Evidencia de código y docs existentes

- `ProcessCollector._snapshot()` (`agent/collectors.py:236-240`) filtra la denylist **antes** del
  diff — prevención real en la fuente, no post-filtro. Confirmado correcto.
- Denylist (`agent/config.py:74-79`): 14 nombres de procesos de sistema Windows (`svchost.exe`,
  `explorer.exe`, `dllhost.exe`, etc.). No incluye navegadores ni ningún proceso de uso normal del
  usuario.
- Medición original (`docs/general/accion1_excepcion_recurso_y_ruido_fondo.md`, corrida 3, la más
  limpia): 3 eventos en 75.6s, **todos** de `ProcessCollector` — `svchost.exe` x2 (hoy filtrado) +
  `chrome.exe` x1 (**no** filtrado, por diseño deliberado: filtrar por dueño de sesión tapaba
  justo ese tipo de ruido, ver `docs/general/sesion_cu04_en_aprendizaje.md:44-47`).
- La "validación en vivo" que cita `CLAUDE.md:60` (`sesion_cu04_en_aprendizaje.md:50-51`) es angosta:
  solo confirma que `svchost.exe` desaparece del snapshot de `ProcessCollector`. **No** es una
  re-corrida de la metodología de volumen ("N eventos en X segundos") de la medición original.
- Ningún script de medición de ruido idle quedó comiteado en el repo (`noise_breakdown.py` quedó en
  scratchpad de una sesión anterior, nunca comiteado).
- `AppAccessCollector`/`NetworkCollector`/`FileSystemCollector` no comparten la denylist de
  `ProcessCollector` — son allowlist/scope-based, bajo ruido por diseño pero sin medir.

### Medición local de esta sesión

Se corrió un script standalone (scratchpad de esta sesión, no comiteado, sin ningún request HTTP —
verificado por grep antes de correrlo, no toca API/Redis/Postgres) que instancia
`ProcessCollector`/`AppAccessCollector`/`NetworkCollector` con la denylist de CU-04 activa, sondeando
cada 1s (`DEFAULT_POLL_INTERVAL_SEC`) durante 90.2s en esta máquina de desarrollo:

```
Total eventos: 13
Desglose: {'process': 13, 'app': 0, 'net': 0}
  brave.exe: 4 app_enabled + 1 app_disabled
  git.exe:   4 app_enabled + 4 app_disabled
```

Lectura: `brave.exe` (navegador, no cubierto por la denylist — mismo tipo de ruido que `chrome.exe`
en la medición original, confirma que el gap sigue vigente) y `git.exe` (probable ruido cruzado de
esta misma sesión de Claude Code ejecutando comandos git en paralelo durante la medición — **no** es
ruido "puro" de máquina idle, limitación de esta corrida). 13 eventos/90s ≈ 8.7 eventos/min —
extrapolado, agotaría el umbral por defecto de 20 eventos (`umbral_aprendizaje`) en ~2.3 minutos.

**Limitaciones de esta medición**: una sola máquina, una sola corrida, con contaminación conocida
(git.exe de la propia sesión de Claude Code). No es una muestra representativa ni reemplaza una
medición controlada en una máquina realmente idle. Se reporta como refresco empírico, no como
benchmark definitivo.

### Conclusión

El denylist de CU-04 hace exactamente lo que fue diseñado para hacer: elimina el ruido de procesos
de sistema Windows (`svchost.exe`-clase) del cómputo de `total_events`. Pero **no** cubre — por
diseño deliberado, no por descuido — el otro tipo de ruido medido originalmente: procesos de
navegador con el mismo usuario/sesión que el agente (`chrome.exe` originalmente, `brave.exe` en esta
corrida). Nadie re-corrió la metodología de volumen completa después del fix hasta esta sesión, y la
corrida de esta sesión confirma que ese ruido residual sigue siendo suficiente para agotar el umbral
de aprendizaje en pocos minutos en una máquina con un navegador abierto.

No se propone ninguna acción de código en esta entrega (fuera de alcance de este diagnóstico,
puramente read-only). Si se decide atacarlo en una sesión aparte, las opciones ya evaluadas y
rechazadas en `sesion_cu04_en_aprendizaje.md` (filtro por dueño de sesión) siguen sin resolver el
caso navegador; haría falta una estrategia distinta (ej. filtrar por nombre de proceso específico del
navegador, con el mismo trade-off de "tapar señal legítima" que ya se documentó).

## Archivos afectados en esta sesión

- Tarea 1 → `CLAUDE.md` (línea 63, oración agregada)
- Tarea 2 → `docs/general/requerimientos_funcionales_50porciento.md` (línea 307)
- Tarea 3 → solo este archivo nuevo (diagnóstico read-only; el script de medición quedó en el
  scratchpad de la sesión, no en el repo)

Los 3 cambios son independientes y están en archivos distintos — separables al comitear.
