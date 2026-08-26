# Fix npm audit frontend — 2026-08-26

Rama `fix/npm-audit-frontend`, creada desde `analysis/auditoria-frontend`. Aplica `npm audit fix` sobre
`frontend/` para resolver las 4 vulnerabilidades identificadas en `docs/general/
auditoria_frontend_20260826.md`. **No commiteado** — cambios en working tree para revisión manual del
autor.

## Versiones antes/después

| paquete | antes | después | tipo bump |
|---|---|---|---|
| react-router-dom | 7.18.1 | 7.18.2 | patch |
| react-router (transitivo) | 7.18.1 | 7.18.2 | patch |
| nanoid (transitivo, vía postcss) | 3.3.16 | 3.3.18 | patch |
| postcss (transitivo, vía vite) | 8.5.19 | 8.5.26 | patch |

Ningún bump de major. `frontend/package.json` no cambió (los rangos `^` ya cubrían las versiones
nuevas) — único archivo modificado: `frontend/package-lock.json` (14 líneas cambiadas).

## npm audit post-fix

```
found 0 vulnerabilities
```

Las 4 vulnerabilidades (react-router-dom/react-router alto, nanoid alto, postcss moderado) quedaron
resueltas limpio, sin `--force` ni workaround.

## npm run build

```
> frontend@0.0.0 build
> tsc -b && vite build
...
✓ 2543 modules transformed.
✓ built in 3.97s
```

Exit 0. Warning preexistente y no relacionado: chunk `index-*.js` de 787.95 kB supera 500 kB (aviso de
Rolldown/Vite sobre code-splitting) — ya existía antes de este fix, no introducido por el bump de
dependencias.

## Tests

**No hay suite de tests de frontend** — `frontend/package.json` no define script `"test"`. Confirmado,
no se agregó ninguno (fuera de alcance de esta tarea). Cobertura de tests dispareja entre partes del
proyecto, consistente con sesiones anteriores.

## Smoke test manual

`npm run dev` levantó en `http://localhost:5173/` sin errores en el log del server Vite. `curl` a la
raíz devolvió `HTTP 200`. **Limitación**: no hay tool de automatización de browser disponible en este
entorno — no se pudo inspeccionar la consola JS del navegador real. El smoke test cubrió únicamente
arranque del server + respuesta HTTP, no errores de runtime en cliente. Proceso dev cerrado al
terminar.

## Resumen

Las 4 vulnerabilidades resueltas limpio, sin major bump, build sano. Único hueco: verificación de
consola de browser no realizada por falta de tooling — si el autor quiere esa capa de confianza extra,
recomendable correr `npm run dev` y abrir la app manualmente antes de mergear.
