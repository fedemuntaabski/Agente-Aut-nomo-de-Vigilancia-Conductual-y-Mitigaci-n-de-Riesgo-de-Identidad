# legacy/

Andamiaje de una app previa de ingesta con auth JWT vía Supabase
(`app.main`, `app.config`, `app.dependencies`, `app.routes`, `app.services`,
`app.models`). **Quedó fuera del alcance final** y está roto desde el punto de
partida de Fase 7 (`app/routes/ingest.py` importa `ueba.scoring`, un módulo que
no existe; `app/config.py` exige credenciales reales de Supabase al importarse).

El sistema activo es la API de scoring `app.scoring.*`
(`uvicorn app.scoring.main:app --port 8001`), totalmente desacoplada de este
código. Se conserva acá sólo como referencia histórica; no se ejecuta ni se
importa desde ningún componente activo.
