# Cierre v7.3 — requerimientos, casos de uso e historias de usuario

Rama `docs/requerimientos-v7-3` (desde `docs/requerimientos-v7-2`). Sin commit ni push. Código sin tocar.

**Entregables**
- `docs/requerimientos/Requerimientos_CasosDeUso_HistoriasUsuario_v7_3.docx` (copia del v7.2; v7.2 intacto).
- `docs/requerimientos/requerimientos_v7_3_para_latex.md` (30 RF, 15 RNF).
- Este archivo.

## 1. Cambios aplicados (docx y md)

| # | Dónde | Cambio |
|---|---|---|
| 1 | Tabla RNF | Fila **RNF-14** (Concurrencia), texto y estado pedidos, sin cambios |
| 2 | Tabla RNF | Fila **RNF-15** (Usabilidad), texto pedido; **estado ajustado** (ver §2) |
| 3 | RNF-09 | "cadena sin verificación ejecutada" → "verificación manual de la cadena ejecutada (2026-08-28) sin test automatizado" |
| 4 | Resumen matriz | "13 RNF — 5 Implementado" → "15 RNF — 7 Implementado" (5 Parcial, 1 No implementado, 2 No verificable: suma 15) |
| 5 | Portada | Versión 7.2 → 7.3 (4 de octubre de 2026) |
| 6 | Anexo A | Fila **v7.3** |

## 2. Evidencia

**RNF-14 — coincide.**
- `api/app/scoring/redis_state.py:481-512`, `update_state()`: `pipe.watch(key)` :500, `pipe.multi()` :503, `pipe.execute()` :505, `except redis.WatchError` con backoff y jitter :507-509, `max_retries=20` :480.
- `scripts/ensayo_concurrencia_redis.py` existe (N requests concurrentes, mismo uid, ThreadPoolExecutor).
- Corrida documentada: `docs/api/dependencias_upstash_supabase.md` §0.6 (2026-08-04) — baseline 4/20 con HTTP 500 (`max_retries=5`); tras el fix, 20/20, 30/30 y 20/20 contra Upstash real (70/70).

**RNF-15 — coincide el componente, no la verificación.**
- `frontend/src/components/RiskBadge.tsx` (color/etiqueta por posición ordinal vía `lib/nivelDisplay.ts`) se reutiliza en `UsersListPage.tsx:99`, `AlertsPage.tsx:84`, `UserDetailPage.tsx:160` y `UserScoreCard.tsx:69`.
- **No hay evaluación heurística de usabilidad documentada** en `docs/` (las únicas menciones de "heurística" son otras cosas, ej. RFC1918 en el agente). Con confirmación del autor, el estado quedó: "Implementado — componente único de insignia de nivel reutilizado en las vistas; sin evaluación heurística formal documentada". Si se hace la evaluación, se restituye la frase pedida.

**RNF-09 — existe corrida documentada.**
- `docs/general/hash_chain_eventos_crudos_implementacion.md` §4: `scripts/verify_hash_chain.py` corrido tras el backfill → "Verificacion OK: cadena hash intacta en los 13 uid(s)", 0 discrepancias. Fecha 2026-08-28 deducida del uid de prueba `smoketest-hashchain-1787926620` (epoch); el documento no trae la fecha escrita.
- Se mantiene "ni inmutabilidad; esquema no estricto".

## 3. Pendientes / para revisar
- Anexo B no se tocó: no menciona los títulos de RNF-14/15 (provienen del pedido, no reconstruidos).
- La fecha 2026-08-28 de RNF-09 sale del epoch del uid; confirmar.
- Sin conversión a PDF para inspección visual; la fila clonada de cada tabla conserva el sombreado alterno por paridad.
