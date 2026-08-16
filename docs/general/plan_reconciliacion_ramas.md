# Plan de reconciliación de ramas — `mejoraDashboard` vs `origin/demo50%`

> Documento de propuesta, 2026-08-13 (auditoría pre-50%). **No ejecuta ningún cambio de estado
> de git.** Ningún merge, cherry-pick ni push fue realizado como parte de este documento — queda
> a criterio y autorización explícita del autor en una sesión aparte.

## Estado real verificado (no hay divergencia que reconciliar)

Contra lo que el enunciado original de la auditoría asumía (posible desincronización entre
ambas ramas), la verificación con git muestra que **`origin/demo50%` ya está completamente
mergeada en `mejoraDashboard`**, vía el merge commit `692689d`:

```
*   692689d Merge branch 'demo50%' of .../Agente-Aut-nomo-de-Vigilancia-Conductual-y-Mitigaci-n-de-Riesgo-de-Identidad into mejoraDashboard
|\
| * 48b1830 documentos al dia del 50%
| * 77a3fa1 propmt demo
* | b223379 Actualizacion de documentacion
* | 8b94ac9 Mejora de dashboard (estetica)
* | f2abe5a mejora agente + fix error riesgo
|/
* 7a32858 cambio de la prueba demo
```

Verificaciones concretas:

- `git merge-base mejoraDashboard origin/demo50%` → `48b1830` — que es exactamente el tip de
  `origin/demo50%`. Es decir, `demo50%` es un ancestro directo de `mejoraDashboard`, no una
  rama divergente.
- `git merge-base --is-ancestor origin/demo50% mejoraDashboard` → sí.
- `git log --oneline mejoraDashboard..origin/demo50%` → **vacío**. No hay ni un commit en
  `demo50%` que falte en `mejoraDashboard`.
- `git log --oneline origin/demo50%..mejoraDashboard` → 4 commits que `demo50%` no tiene:
  `692689d` (el propio merge), `b223379` ("Actualizacion de documentacion"), `8b94ac9` ("Mejora
  de dashboard (estetica)"), `f2abe5a` ("mejora agente + fix error riesgo").
- Confirmado a nivel de contenido, no solo de grafo: `git diff 48b1830 HEAD -- docs/general/checklist_cumplimiento_50.md`
  y `git diff origin/demo50% HEAD -- docs/general/estado_casos_de_uso.md` dan vacío — ambos
  archivos llegaron intactos a `mejoraDashboard` por el merge.

Los dos commits "ya identificados" en el enunciado original (`77a3fa1`, `48b1830`) son
precisamente los dos commits que existen del lado de `demo50%` en el grafo — ya están dentro de
`mejoraDashboard` desde antes de esta sesión, no es un hallazgo nuevo de hoy.

## Riesgo de conflicto si se mergeara "de verdad"

**Ninguno.** No hay nada que mergear — ya está hecho. Un merge de `origin/demo50%` dentro de
`mejoraDashboard` hoy sería un no-op (fast-forward trivial o "already up to date", según cómo se
invoque), porque `demo50%` es subconjunto estricto de la historia de `mejoraDashboard`.

## Recomendación

Dado que:
1. `mejoraDashboard` es la rama confirmada por el autor para la demo del 18/08.
2. `mejoraDashboard` ya incorpora todo `demo50%` más 4 commits propios (incluyendo las
   correcciones de los Bloques 1-4 de este mismo prompt).
3. No existe ningún commit huérfano en `demo50%` que deba rescatarse.

La recomendación es **declarar `mejoraDashboard` la rama canónica de acá en más**, formalizando
lo que ya es cierto de facto. Dos variantes, sin diferencia técnica de riesgo entre ellas (ambas
son operaciones seguras dado que `demo50%` es ancestro directo):

- **Opción A (sugerida): actualizar `origin/demo50%` para que apunte al mismo commit que
  `mejoraDashboard`.** Es un fast-forward puro (`git push origin mejoraDashboard:demo50%` o
  equivalente) — sin conflicto posible, porque `demo50%` nunca se movió a un commit que
  `mejoraDashboard` no contenga. Ventaja: cualquier link o referencia externa a `demo50%`
  (documentación, README, notas del autor) sigue apuntando a algo actualizado, sin tener que
  rastrear todas esas referencias para cambiarlas a `mejoraDashboard`.
- **Opción B: dejar `demo50%` como está (en `48b1830`) y no volver a leerla ni compararla.**
  Más simple operativamente (cero comandos de git), pero deja una rama "congelada" que alguien
  podría confundir con el estado actual si la abre sin contexto — mayor riesgo de que se vuelva
  a desincronizar *conceptualmente* (no en git, pero sí en la cabeza de quien la mire) antes del
  18/08.

Cualquiera de las dos opciones requiere autorización explícita y ejecución aparte del autor —
este documento no las ejecuta.

## Qué NO hacer

- No mergear `demo50%` dentro de `mejoraDashboard` "por las dudas" — ya está mergeada; repetir
  la operación no suma nada y solo genera un commit de merge vacío o un mensaje confuso de git.
- No borrar `demo50%` sin que el autor lo pida explícitamente — aunque hoy es redundante como
  fuente de commits, puede seguir siendo un punto de referencia histórico o un enlace ya
  compartido con terceros (director de tesis, evaluador).
