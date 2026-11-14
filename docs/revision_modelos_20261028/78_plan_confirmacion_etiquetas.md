# Plan para el próximo `/goal`: cerrar las etiquetas con la revisión del analista

Propuesta. No arranca hasta que vuelva `planilla_analista.csv` llena (aunque sea en parte). Rama `analysis/etiquetado-clue`.

**Objetivo:** reemplazar las cifras provisionales de `77_` por cifras confirmadas por una persona, y decidir con el autor qué se hace con lo que muestran.

**Qué no puede prometer:** siguen siendo juicios de triage sobre seudónimos. No hay recall. Con un solo analista que vio la etiqueta propuesta, el acuerdo va a salir inflado.

## Contexto: leer antes de empezar
Con Read, completo y en orden:
1. `CLAUDE.md`, `docs/contexto/estado_modelos.md`, `docs/contexto/limitaciones.md`
2. `METRICAS_SISTEMA.md` §1.0b, `LIMITACIONES_Y_ESTADO.md` §17
3. `77_etiquetado_resultado.md`, `11j_protocolo_etiquetado.md`, `76b_bitacora_etiquetado.md`
4. Este plan y, si existe, `78c_estado.md`: retomar desde su próximo paso.

## Reglas duras
1. **Timer cada 20 min, primer acto** (`CronCreate`, `7,27,47 * * * *`): fase, último push, línea en la bitácora. No se cancela hasta el cierre.
2. **Las etiquetas de Claude no se tocan.** `etiquetas_claude.csv` quedó congelado en `228b98c`. Lo que cambia es `veredicto_final`, que sale de la planilla.
3. **La planilla del analista no se edita.** Si trae valores fuera del protocolo, se le pregunta al analista; no se corrige a mano.
4. **Sin cifras de detección.** Los nombres siguen siendo "precisión de alertas frente al juicio de revisión" y "días sin alerta que merecían revisión".
5. **Ningún cambio de modelo, umbral ni parámetro en este `/goal`.** Si las cifras sugieren uno, se escribe como propuesta para que decida el autor.
6. **Solo CLUE DEV post-corte.** No se abre HOLDOUT, GUIDE_Test, LANL 2015 ni OpTC. Sin datos sintéticos.
7. **Commit y push tras cada fase**, sin trailers ni menciones de Claude. Nunca `data/`, `.env` ni tokens.
8. **No se toca** `api/`, `agent/`, `frontend/`, artefactos, EC2, Supabase ni `.env`.
9. **Archivos `.md`:** bitácora `78b_`, estado `78c_`, resultado `79_`.
10. **Al cierre:** `METRICAS_SISTEMA.md`, `LIMITACIONES_Y_ESTADO.md`, `01_decisiones.md`, `README.md` de la carpeta, `estado_modelos.md` y plan del siguiente.

## Fases
**F0. Arranque.** Timer, bitácora, estado. Copiar la planilla recibida a `docs/revision_modelos_20261028/etiquetado/planilla_analista.csv` y anotar su SHA-256.
**F1. Validar la planilla.** 403 filas, mismas 10 columnas de etiqueta que la versionada, `analista_confirma` en {si, no, vacío}, veredictos y categorías dentro del protocolo. Contar cuántos casos revisó.
**F2. Acuerdo.** Entre los revisados: cuántos confirmó, cuántos corrigió y en qué dirección, por categoría y por confianza de Claude. Kappa Claude contra analista, declarando el anclaje. Mirar aparte los 25 casos marcados y los 4 grupos de `77_` §4.
**F3. Cruce final.** `python scripts/etiquetado/cruzar.py > etiquetado/cruce.md` (ya usa el veredicto del analista donde lo hay). Tabla "antes y después" contra `77_` §2. Si el analista revisó solo una parte, reportar también solo sobre lo revisado.
**F4. Lectura.** `79_`: qué quedó confirmado de `77_` §3 y qué no. En particular las 58 alertas de solo novedad y los días sin alerta de `comparticion_externa`.
**F5. Propuestas para el autor**, sin implementar: qué hacer con la novedad al nivel, si conviene sumar el tipo de operación (compartir, sacar clave) como señal, si hace falta un segundo analista sin ver la etiqueta para medir acuerdo real.
**F6. Cierre** (regla 10), último push, cancelar el timer.

## Verificación
1. `cruzar.py` corre con la planilla y su autochequeo pasa.
2. `git diff 228b98c -- docs/revision_modelos_20261028/etiquetado/etiquetas_claude.csv` vacío.
3. SHA-256 de los 9 artefactos igual al inicio; `git status` sin cambios en `api/`, `agent/`, `frontend/`.

## Si la planilla no vuelve
Las cifras de `77_` se citan como provisionales, con esa palabra, o no se citan.
