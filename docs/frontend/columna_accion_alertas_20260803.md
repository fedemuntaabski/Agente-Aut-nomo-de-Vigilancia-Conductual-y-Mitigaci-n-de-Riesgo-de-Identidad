# Columna "Acción" en /alertas y / (Usuarios) — accion_sugerida en GET /usuarios

Fecha: 2026-08-03

## Motivación

`accion_sugerida` ya se calcula y persiste en la API (`UserScoringState.last_accion_sugerida`)
y ya viajaba en `GET /usuarios/{uid}/score`, pero `GET /usuarios` — lo único
que consume `/alertas` — no lo incluía. La postcondición de CU-01 pide que
"el incidente aparece en el dashboard con severidad y acción aplicada"; antes
de este cambio solo se cumplía la parte de severidad.

## Qué se tocó

### Backend

`api/app/scoring/schemas.py`, `UsuarioResumen` (usado por `GET /usuarios`):
```diff
 class UsuarioResumen(BaseModel):
     uid: str
     risk_score_hibrido: float | None
     nivel_sugerido: str | None
     cobertura: str
+    accion_sugerida: str | None
     ultima_actividad: str | None
```
Declarado `str | None` (nullable), **no** `str` como en `EventoScoreOut.accion_sugerida`.
Motivo: `EventoScoreOut` solo es seguro con tipo no-nullable porque `get_score`
(`routes.py`) tiene un guard 404 cuando `state.last_cobertura is None`.
`list_usuarios` no tiene ese guard — lista todos los uids de `list_uids()` sin
filtrar — así que un uid recién visto (sin veredicto de `process_event`
todavía) puede tener `state.last_accion_sugerida = None`. Mismo criterio ya
usado para `accion_id`.

`api/app/scoring/routes.py`, `list_usuarios` (línea ~154):
```diff
             UsuarioResumen(
                 uid=uid,
                 risk_score_hibrido=state.last_risk_score_hibrido,
                 nivel_sugerido=state.last_nivel_sugerido,
                 cobertura=state.last_cobertura or "sin_score",
+                accion_sugerida=state.last_accion_sugerida,
                 ultima_actividad=state.continuity.last_time,
             )
```
`state` ya estaba cargado en el loop (`load_state(uid)`, línea 152) — sin
query extra a Redis.

### Frontend

`frontend/src/types/schemas.ts`, `UsuarioResumenSchema` (Zod):
```diff
 export const UsuarioResumenSchema = z.object({
   uid: z.string(),
   risk_score_hibrido: z.number().nullable(),
   nivel_sugerido: NivelSchema,
   cobertura: CoberturaSchema,
+  accion_sugerida: z.string().nullable(),
   ultima_actividad: z.string().nullable(),
 })
```
Necesario aparte del cambio de backend: Zod descarta en silencio cualquier
campo no declarado en `.parse()` — sin este edit la UI nunca vería el dato
aunque el curl ya lo mostrara. No hizo falta tocar `frontend/src/types/index.ts`
(el tipo `UsuarioResumen` se infiere vía `z.infer<>`), ni `client.ts` (ya
reenvía `X-API-Key` en `get()`, fix de la sesión previa).

`frontend/src/pages/AlertsPage.tsx`: nueva columna "Acción" entre "Nivel" y
"Última actividad" (thead + celda `{u.accion_sugerida ?? '—'}` — nunca string
vacío/undefined crudo), `colSpan` de la fila vacía `4 → 5`.

`frontend/src/pages/UsersListPage.tsx`: mismo patrón, columna "Acción" entre
"Nivel" y "Cobertura", mismo `colSpan` 4 → 5.

## Decisión de alcance (punto 3 del pedido)

El pedido puntual era solo `/alertas`. Se agregó la misma columna también a
`UsersListPage.tsx` (route `/`, título "Usuarios (N)") porque:

- Comparte el mismo hook (`useUsersList`), la misma llamada (`GET /usuarios`)
  y el mismo tipo (`UsuarioResumen`) que `AlertsPage.tsx` — una vez tocado el
  schema Zod, el dato ya estaba disponible sin ningún cambio de fetch/tipo
  adicional.
- El cambio en sí es mecánico: un `<th>` y una `<td>` con el mismo fallback
  `?? '—'`, siguiendo un patrón ya usado en la misma tabla para `ultima_actividad`.

Esto cumple el criterio "si es trivial, agregalo también" — no se tocó
superficie fuera de lo que el cambio de schema ya exponía gratis.

**Aclaración de nombres**: la página cuyo label de navegación es literalmente
"Con historial" es `HistorialUsuariosPage.tsx` (route `/historial`), **no**
`UsersListPage.tsx`. No son la misma página — confusión posible por las
capturas mencionadas en el pedido.

### Por qué NO se tocó `HistorialUsuariosPage.tsx`

Usa un endpoint y tipo completamente distintos: `GET /usuarios/historial` vía
`useUsuariosHistorial`, con `UsuarioHistorialItemSchema = z.object({ uid: z.string() })`
— solo tiene `uid`, sin `nivel_sugerido`/`cobertura`/`accion_sugerida`.
Agregar la columna ahí implicaría diseñar y tocar un endpoint/schema de
backend nuevo, fuera del alcance de este pedido (que es "reusar el dato ya
expuesto por el cambio de `GET /usuarios`", no crear una superficie nueva).

## Verificación realizada

Regla de sesión respetada: agente siempre con `--dry-run-enforcement`, sin
enforcement real en ningún momento.

1. Housekeeping previo: encontrado residuo de sesión anterior — dos pares de
   procesos (`uvicorn`+`agent.main`) colgados ocupando el puerto 8001 (un
   detalle nuevo: cada proceso lanzado desde `.venv/Scripts/python.exe`
   aparece en `tasklist` como **dos** PIDs — uno con la ruta del venv y otro
   con `C:\Python312\python.exe`, padre/hijo del mismo proceso lógico; hay que
   matar ambos PIDs por servicio, matar solo uno no libera el puerto).
   También se encontró `C:\PFI_DEMO\country_override.txt` (contenido `RU`)
   residual de una corrida anterior — no estaba contemplado en el chequeo
   inicial porque se buscó solo dentro del repo, no en `C:/PFI_DEMO`. Todo
   limpiado antes de arrancar. Los procesos `node`/`vite` (frontend dev
   server) encontrados corriendo se dejaron intactos — no forman parte del
   housekeeping pedido y su HMR ayuda a reflejar el cambio sin reiniciar.

2. Aplicados los 4 edits (2 backend + 2 frontend, más el edit espejo en
   `UsersListPage.tsx`).

3. API levantada (venv, puerto 8001, `SCORING_FAKE_REDIS=1 SCORING_API_KEY=ASD
   SCORING_ADMIN_KEY=ASD` ya presentes en `.env` raíz):
   ```
   cd api
   ../.venv/Scripts/python.exe -m uvicorn app.scoring.main:app --port 8001
   → Application startup complete. Uvicorn running on http://127.0.0.1:8001
   ```

4. Agente en dry-run:
   ```
   .venv/Scripts/python.exe -m agent.main --uid demo-pfi --country AR --api-key ASD \
     --dry-run-enforcement --log-file docs/logs/columna_accion_agent.log
   ```
   (Primer intento arrancó con el `country_override.txt` residual todavía
   presente — declaró RU desde el inicio en vez de AR. Se detuvo, se borró el
   archivo, se reinició limpio antes de correr la demo.)

5. Demo:
   ```
   .venv/Scripts/python.exe scripts/demo_exfil.py --ciclos 14 --pausa 1.2 --vpn RU --vpn-desde-ciclo 7
   → ... >> saliendo por VPN (RU) ... exfiltracion completada (el agente no intervino)
   ```
   Exit 0, "el agente no intervino" confirma dry-run real (sin enforcement).

6. Curl de verificación (output real, no inventado):
   ```
   curl -i -H "X-API-Key: ASD" "http://127.0.0.1:8001/usuarios?limit=100&offset=0"

   HTTP/1.1 200 OK
   {"items":[{"uid":"demo-pfi","risk_score_hibrido":92.4289640397337,
              "nivel_sugerido":"critico","cobertura":"completa",
              "accion_sugerida":"Alerta inmediata y restriccion preventiva de permisos hasta revision.",
              "ultima_actividad":"2026-08-03T19:38:59+00:00"}],
    "total":1,"limit":100,"offset":0}
   ```
   Cruzado contra `GET /usuarios/demo-pfi/score` en el mismo instante:
   ```
   curl -i -H "X-API-Key: ASD" "http://127.0.0.1:8001/usuarios/demo-pfi/score"

   HTTP/1.1 200 OK
   {"uid":"demo-pfi","risk_score_hibrido":92.43406108752362,
    "nivel_sugerido":"critico","cobertura":"completa",
    "accion_sugerida":"Alerta inmediata y restriccion preventiva de permisos hasta revision.",
    "accion_id":"terminar_y_denegar", ...}
   ```
   `accion_sugerida` idéntico en ambos endpoints, coherente con
   `nivel_sugerido: critico`. Confirma que `GET /usuarios` expone el mismo
   dato que ya exponía `GET /usuarios/{uid}/score`.

## Qué falta que haga el autor

No hay herramienta de navegador en este entorno de ejecución — la
confirmación visual de la columna "Acción" en `/alertas` y en `/` (Usuarios)
queda pendiente. Con `npm run dev` corriendo, HMR de Vite debería reflejar el
cambio sin reiniciar el dev server; si no, alcanza con recargar (F5). Mismo
criterio que en `docs/frontend/auth_alertas_401_20260803.md`.

## Housekeeping de la sesión

- Puerto 8001: encontrado ocupado al empezar (residuo de sesión previa, 2
  pares de procesos) — limpiado antes de arrancar, liberado al cerrar.
- `C:/PFI_DEMO/confidencial`: vacía antes y después.
- `country_override.txt`: encontrado residual (`RU`) en `C:\PFI_DEMO\` antes
  de empezar — no se detectó en el chequeo inicial por buscar solo en el
  repo; borrado, y vuelto a aparecer (esperado, lo crea `demo_exfil.py` para
  simular el ciclo VPN) y borrado de nuevo al cerrar.
- Todos los procesos API + agente detenidos al cerrar (recordar matar ambos
  PIDs del par venv/`Python312` por servicio). `node`/`vite` del autor
  dejados corriendo, sin tocar. Logs de `docs/logs/` no borrados.

No se hizo `git add`/`git commit`.
