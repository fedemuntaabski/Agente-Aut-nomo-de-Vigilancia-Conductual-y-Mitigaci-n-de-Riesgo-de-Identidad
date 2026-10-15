# Plan de demo ajustado — 2026-10-15

Base: `docs/general/manual_grabacion_6_escenas.md` (7 escenas + Escena 7 en AWS) contrastado con lo que efectivamente corrió en `revision_requerimientos_v7_5_20261015.md`. El dashboard **no se vio en navegador** en esta revisión; lo visual sale de lectura de código y del manual.

## 1. ¿Las escenas tienen sentido para lo que propone el sistema?

Narrativa del sistema: captura (PEP) → decisión (PDP) → persistencia → visualización → explicabilidad, más IAM como segundo PEP.

| Escena | Qué demuestra | Requerimientos | Veredicto |
|---|---|---|---|
| 1 Bajo riesgo | Actividad normal no escala | RF-03/05 | Sirve como control negativo. Mantener. |
| 2 Exfiltración | Ciclo completo hasta enforcement real | RF-01..11, HU-01..04 | Es la escena central. **Probada hoy** (crítico 98,5, `terminar_y_denegar`, confirmación, revert). Ajustar la promesa de "alto sostenido": hoy saltó de `medio` a `crítico`. |
| 3 App no monitoreada | Otro vector (app fuera de inventario) | RF-01 | Débil: sube solo a `medio` y depende del ruido de la máquina. Opcional; mostrar como "vector distinto", sin prometer nivel. |
| 4 Catálogo de acciones | Las 6 acciones configurables | RF-08, RF-14 | Limitación documentada (4/6 observables). Mantener solo si hay tiempo; decirlo de frente. |
| 5 Conexión de red | `NetworkCollector` | RF-01 | Útil como cobertura del colector; baja prioridad. |
| 6 Umbrales | Config en caliente y rechazo | RF-12..14, RF-17 | Muy buena para CU-02. Probada hoy por API. |
| 7 IAM/Keycloak | UEBA ↔ IAM en los dos sentidos | RF-28..34, HU-16/17 | El mayor diferencial. Probada en AWS hasta `iam_nivel=critico` + sesiones cerradas; **falta** el tramo visual (sesión muerta y OTP). |

**Huecos de la demo respecto de los requerimientos** (no hay escena para ellos): CU-04 cold-start (RF-23..27, HU-11..13), CU-03 historial de reentrenamientos (RF-22, HU-10), notificación por correo (RF-15, HU-07), auditoría (RF-17), y alta/orden de proveedores IAM (RF-33, HU-16 c3/c4). Salvo CU-04, se muestran en el dashboard sin generar eventos.

## 2. Orden recomendado

1. **Escena 6** (2 min): umbrales/acciones/auditoría; abrir `/auditoria` (ojo: la entrada IAM se ve como `[object Object]`, no abrirla en cámara hasta corregirlo).
2. **Escena 1** (control): bajo riesgo.
3. **Escena nueva CU-04** (3 min, sin script nuevo): `test-demo-nuevo` desde el agente o `curl`; mostrar badge "En aprendizaje n/21", subir hasta el umbral, ver que la acción pasa de atenuada a normal. Mostrar un `file_*` que **no** se atenúa.
4. **Escena 2** (clímax): exfiltración con `--ciclos 14`. Preferir `--dry-run-enforcement` en vivo; mostrar el log de la corrida real hecha hoy como evidencia de enforcement.
5. **Escena 7** (cierre): IAM. En local con Keycloak, o en AWS.
6. Cierre: historial de reentrenamientos y `/umbrales` → proveedores IAM (RF-33), sin ejecutar nada.

## 3. Correcciones antes de grabar

1. **Config viva**: Redis (compartido local/AWS) está en umbrales 40/**60**/90 y aprendizaje **21**. Restaurar a 40/70/90 y 20 con `PUT` o actualizar el guion. Decidir una sola.
2. **Escena 2**: no prometer `alto` sostenido; con `--vpn-desde-ciclo 4` hoy pasó a `crítico` directo. Dejar dicho que depende del ruido de fondo.
3. **Revert de ACL**: `icacls /restore` falla (1300) y cae a `/remove:d`. No decir "restaura la ACL exacta"; ejecutar el revert **elevado** o mostrar el resultado tal cual.
4. **Escena 7 AWS**: la API local tiene que estar apagada (mismo Redis y Supabase). Prender con `prender.ps1`, agente con key individual (`manage_agent_key.py alta ... --uid demo-pfi`), `reset_iam_demo.py` entre tomas. El `demo-pfi` de Keycloak AWS quedó hoy en `critico` y sin OTP: resetear antes de la primera toma.
5. **Latencia**: no decir "tiempo real" para el extremo a extremo. Con infraestructura real: ~1 s local y ~3 s hacia la EC2 (medido). El enforcement local no espera la respuesta de IAM, pero sí la respuesta HTTP al agente.
6. **Bug del dashboard** (`AuditoriaPage.tsx:236`): corregir antes de mostrar auditoría con cambios de IAM, o evitar esa fila.
7. **Docs viejos de la demo del 18/08** (`guion_demo_50porciento_1.md`, `manual_demo_18082026.md`, `puntos_criticos_demo.md`): marcar como históricos; contradicen el estado actual (TLS, login, 4 niveles, `--vpn-desde-ciclo 7`).
8. **Cold-start**: el primer evento de un uid nuevo sale `alto` (visto 76,6) por baseline poblacional. Preparar la respuesta: el nivel se informa, la acción se atenúa (RF-25).

## 4. Respuestas a preguntas probables del jurado (con lo medido)

- *¿Por qué CU-01 2b dice que el agente aplica acciones sin API?* No lo hace: sin veredicto del PDP no hay acción posible; vigila y bufferiza (PEP/PDP). Medido: el breaker abre a los 3 × 401.
- *¿Se cumple RNF-01?* El criterio no tiene número. Medido: cómputo local ~15 ms (declarado), extremo a extremo con Redis y Postgres reales ~1 s local y ~3 s hacia AWS.
- *¿Qué no está probado?* Promoción real de un modelo nuevo (RF-21), Entra ID, correo de notificación y OTP en el re-login.

## 5. Checklist previo

- [ ] `GET /config/umbrales` y `/config/aprendizaje` = valores del guion.
- [ ] `reentrenamiento_automatico=False`.
- [ ] Una sola API contra Redis/Supabase (local **o** AWS).
- [ ] `C:\PFI_DEMO\event_buffer.jsonl` vacío; sin `country_override.txt` ni `islocalip_override.txt`.
- [ ] `reset_iam_demo.py --uid demo-pfi` si hay Keycloak.
- [ ] Revert elevado probado antes de la toma.
