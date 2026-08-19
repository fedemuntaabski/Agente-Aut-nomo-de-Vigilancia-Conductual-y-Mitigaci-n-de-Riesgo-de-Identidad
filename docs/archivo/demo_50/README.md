# Demo del 50% — 18/08/2026

> **Archivado 2026-08-19** — la demo del 18/08/2026 ya ocurrió; esta carpeta queda como
> registro histórico.

Índice de todo lo necesario para presentar CU-01 y CU-02, con contraste
explícito entre caso bueno (usuario normal, bajo riesgo) y caso malo
(exfiltración, score alto, enforcement disparado).

## Orden sugerido

1. `docs/manual_demo_18082026.md` — runbook operativo, escena por escena (seguir este).
2. `docs/guion_demo_50porciento_1.md` — guion maestro con talking points y comandos exactos.
3. **Caso bueno** — `scripts/README.md` sección "usuario normal, bajo riesgo": `python scripts/caso_bajo_riesgo.py`.
4. **Caso malo** — `scripts/README.md` sección "exfiltración, alto riesgo": `ensayo_demo_pep.py` (ensayo seguro) o `demo_exfil.py` (en vivo).
5. **Catálogo completo de acciones** — `scripts/README.md`: `python scripts/catalogo_acciones.py`.
6. RF-11 (confirmación de ejecución al PEP): ver escena dedicada en el manual — hoy se muestra con log de respaldo, no video (ver `evidencia/NOTA.md`).

## Contenido de esta carpeta

- `docs/` — copias de los 3 docs de guion/manual (los originales en `docs/general/`
  y raíz siguen siendo la fuente; estas copias son para tener todo junto el día de la demo).
- `scripts/README.md` — **no** son copias de los scripts (romperían imports si se movieran,
  ver `auditoria_demo_50.md`), es la referencia con el comando exacto de cada uno.
- `evidencia/` — vacía por ahora, ver `NOTA.md`.

## Gaps conocidos y cómo se cerraron

Ver `docs/gaps_conocidos.md`. Resumen: faltaba caso bueno y catálogo completo de
acciones — ambos ya tienen script nuevo, corrido y verificado
(`scripts/caso_bajo_riesgo.py`, `scripts/catalogo_acciones.py`). Sigue faltando
evidencia grabada para RF-11 (usar el log de respaldo mientras tanto). El login
de CU-02 está conectado desde el commit `27ed13a` (2026-08-09) — ya no es un
punto pendiente de la demo.

## Referencia completa

Ver `auditoria_demo_50.md` en la raíz del repo — inventario completo de scripts/
docs/datasets con RF/CU, fragilidad de imports y side-effects.
