"""Genera el informe Word de la Fase 8 (dashboard web UEBA): decisiones
tomadas, cambios de backend, arquitectura del frontend, y verificación
end-to-end. Es un resumen de lo ya hecho — no reejecuta ni recalcula nada.
"""
from pathlib import Path

from docx import Document
from docx.shared import Pt

REPO_DIR = Path(__file__).resolve().parent.parent
OUTPUT_DIR = REPO_DIR / "reports" / "fase8_dashboard"
DOC_PATH = OUTPUT_DIR / "informe_fase8_dashboard.docx"


def add_code(doc: Document, text: str) -> None:
    p = doc.add_paragraph()
    run = p.add_run(text)
    run.font.name = "Consolas"
    run.font.size = Pt(9)


def add_bullets(doc: Document, items: list[str]) -> None:
    for item in items:
        doc.add_paragraph(item, style="List Bullet")


def build_introduccion(doc: Document) -> None:
    doc.add_heading("1. Objetivo", level=1)
    doc.add_paragraph(
        "Construir el dashboard web definido en el alcance original del PFI: un panel "
        "que permite (a) visualizar en tiempo real el nivel de confianza/riesgo de "
        "cada usuario y (b) ajustar los umbrales que definen las acciones del sistema "
        "(bajo/medio/alto/crítico), consumiendo la API de scoring en tiempo real ya "
        "construida en la Fase 7 (api/app/scoring/), sin reentrenar ni modificar el "
        "motor de IA."
    )
    doc.add_heading("1.1 Gap detectado en la exploración inicial", level=2)
    doc.add_paragraph(
        "La API de Fase 7 solo exponía GET /usuarios/{uid}/score, que requiere conocer "
        "el uid de antemano — no existía ningún endpoint de listado. Tampoco existía "
        "CORSMiddleware en app/scoring/main.py, necesario para que un frontend en otro "
        "puerto (Vite, 5173) pudiera consumir la API desde el navegador. Además, el "
        "README y docker_config/docker-compose.yml ya presuponían una carpeta "
        "dashboard/ que nunca se había creado."
    )


def build_decisiones(doc: Document) -> None:
    doc.add_heading("2. Decisiones tomadas antes de implementar", level=1)
    doc.add_paragraph(
        "Se plantearon como propuestas con pros/contras y se esperó aprobación "
        "explícita antes de tocar api/app/scoring/, tal como pedía el encargo."
    )

    doc.add_heading("Decisión A — Listado de usuarios", level=2)
    doc.add_paragraph("Elegida: Opción 1 — nuevo endpoint GET /usuarios en la API.")
    doc.add_paragraph(
        "Alternativa descartada: que el dashboard mantenga su propia lista estática "
        "de uids (cargada de un JSON/CSV de ejemplo). Se descartó porque desactualiza "
        "con el tiempo, no distingue uids sin score todavía, y duplica la fuente de "
        "verdad (archivo estático vs. estado real en Redis). La opción elegida usa "
        "SCAN sobre Redis (nunca KEYS, para no bloquear el servidor) como única "
        "fuente de verdad, sin mantenimiento manual."
    )

    doc.add_heading("Decisión B — Actualización en tiempo real", level=2)
    doc.add_paragraph("Elegida: polling con TanStack Query cada 5-10s (7s de punto medio).")
    doc.add_paragraph(
        "Alternativa descartada: WebSocket. La API no tiene infraestructura de push "
        "(no hay pub/sub ni servidor WS), y agregarla habría sido un cambio de "
        "arquitectura no pedido. El volumen de usuarios y tráfico de este proyecto "
        "académico no lo justifica — polling es la solución KISS."
    )

    doc.add_heading("Decisión C — Nombre de la carpeta del frontend", level=2)
    doc.add_paragraph("Elegida: frontend/ (no dashboard/, pese a que README y docker-compose ya lo mencionaban).")
    doc.add_paragraph(
        "Se actualizaron README.md y docker_config/docker-compose.yml para que "
        "apunten a frontend/ en vez de dashboard/, evitando dejar referencias rotas "
        "a una carpeta inexistente."
    )


def build_backend(doc: Document) -> None:
    doc.add_heading("3. Cambios en el backend (api/app/scoring/)", level=1)
    doc.add_paragraph(
        "Únicos archivos tocados de api/, limitados a lo aprobado en la sección 2."
    )

    doc.add_heading("3.1 redis_state.py", level=2)
    add_bullets(doc, [
        "scan_iter(match=...) agregado al stub _InMemoryRedis (usado en dev/test "
        "con SCORING_FAKE_REDIS=1, antes solo tenía get/set/delete/ping) — necesario "
        "para que el listado funcione igual sin Redis real.",
        "list_uids() nueva: SCAN MATCH scoring:* sobre Redis (nunca KEYS), excluye "
        "la key de config scoring:config:umbrales.",
        "No se agregó ningún campo de timestamp nuevo al estado — se reutiliza "
        "continuity.last_time (ya persistido, hora del último evento de negocio) "
        "como ultima_actividad en el nuevo endpoint, evitando tocar el formato de "
        "estado que valida el test de regresión de Fase 7.",
    ])

    doc.add_heading("3.2 schemas.py — nuevos modelos", level=2)
    add_code(doc, (
        "class UsuarioResumen(BaseModel):\n"
        "    uid: str\n"
        "    risk_score_hibrido: float | None\n"
        "    nivel_sugerido: str | None\n"
        "    cobertura: str\n"
        "    ultima_actividad: str | None\n\n"
        "class UsuariosListOut(BaseModel):\n"
        "    items: list[UsuarioResumen]\n"
        "    total: int\n"
        "    limit: int\n"
        "    offset: int"
    ))

    doc.add_heading("3.3 routes.py — nuevo endpoint GET /usuarios", level=2)
    doc.add_paragraph(
        "Paginación offset/limit simple (limit por defecto 50, tope duro 200; no se "
        "usa el cursor nativo de SCAN porque no se justifica para este volumen y "
        "complicaría el contrato de la API). Orden alfabético estable por uid. El "
        "filtro/orden por nivel de riesgo se resuelve client-side sobre la página ya "
        "traída."
    )

    doc.add_heading("3.4 main.py — CORSMiddleware", level=2)
    doc.add_paragraph(
        "Origen de desarrollo http://localhost:5173 (configurable por la variable de "
        "entorno SCORING_CORS_ORIGINS), métodos GET/POST/PUT, sin allow_credentials "
        "(no hay autenticación en esta fase)."
    )


def build_frontend(doc: Document) -> None:
    doc.add_heading("4. Frontend (frontend/, nuevo)", level=1)
    doc.add_paragraph(
        "Stack: React 18 + Vite + TypeScript + TanStack Query + Recharts + "
        "Tailwind CSS (v4, vía plugin @tailwindcss/vite) + react-router-dom + Zod. "
        "URL base de la API en variable de entorno VITE_API_URL (.env / .env.example), "
        "nunca hardcodeada."
    )

    doc.add_heading("4.1 Estructura de carpetas", level=2)
    add_code(doc, (
        "frontend/\n"
        "  src/\n"
        "    api/        cliente HTTP centralizado: client.ts (fetch + ApiError +\n"
        "                 validacion Zod de cada respuesta), usuarios.ts, scoring.ts,\n"
        "                 umbrales.ts, health.ts\n"
        "    types/       schemas.ts (Zod, incluye UmbralesConfigWithRulesSchema que\n"
        "                 replica _validate_umbrales de config_store.py) + index.ts\n"
        "                 (tipos inferidos)\n"
        "    hooks/       useUsersList, useUserScore, useUmbrales, useHealth\n"
        "                 (unicos que llaman TanStack Query)\n"
        "    components/  RiskBadge, CoverageBadge, UserScoreCard, RiskTimeline,\n"
        "                 ThresholdRangeEditor, ThresholdsForm, HealthArtifactList,\n"
        "                 LoadingState, ErrorState (puros, sin fetching)\n"
        "    pages/       UsersListPage, UserDetailPage, ThresholdsConfigPage,\n"
        "                 SystemHealthPage\n"
        "    lib/         queryConfig.ts (POLL_INTERVAL_MS = 7000, unico lugar de\n"
        "                 configuracion del polling)"
    ))

    doc.add_heading("4.2 Vistas implementadas", level=2)
    add_bullets(doc, [
        "Listado de usuarios: tabla con uid, badge de nivel_sugerido, badge de "
        "cobertura y última actividad; filtrable por nivel (client-side).",
        "Detalle de usuario: risk_score_hibrido actual, acción sugerida, cobertura, "
        "y un gráfico Recharts. Limitación documentada explícitamente en la UI y en "
        "el código: la API solo persiste el último snapshot, no un histórico — el "
        "gráfico muestra un único punto y un aviso visible al respecto.",
        "Configuración de umbrales: formulario con los 4 rangos (bajo/medio/alto/"
        "crítico), sincroniza automáticamente los límites compartidos entre niveles "
        "vecinos para mantener la contigüidad, valida en cliente con Zod las mismas "
        "reglas que _validate_umbrales antes de llamar a la API (bajo empieza en 0, "
        "rangos contiguos sin huecos ni solapes, crítico llega a >=100), y muestra "
        "confirmación visual de éxito/error.",
        "Estado del sistema: consume GET /health, muestra el status general y el "
        "detalle de los 8 artefactos + Redis.",
    ])


def build_verificacion(doc: Document) -> None:
    doc.add_heading("5. Verificación end-to-end realizada", level=1)
    add_bullets(doc, [
        "API de scoring levantada localmente (uvicorn app.scoring.main:app --port "
        "8001, SCORING_FAKE_REDIS=1) y frontend apuntando a esa URL "
        "(VITE_API_URL=http://localhost:8001).",
        "Se reprodujeron los 24 eventos reales de "
        "digital-harlequin-possum-procuratorfiscal (reports/score_hibrido/"
        "regresion_fase7/digital-harlequin-possum-procuratorfiscal.jsonl) vía "
        "POST /eventos en orden cronológico contra el servidor real.",
        "El risk_score_hibrido resultante (63.0484423421954) coincide exacto (bit a "
        "bit) con el valor de referencia documentado en reports/score_hibrido/"
        "ejemplos_decaimiento.csv para la fecha 2021-11-08 — confirma que los "
        "cambios en redis_state.py no alteraron el comportamiento del motor de "
        "scoring existente.",
        "GET /usuarios, GET /usuarios/{uid}/score, GET /config/umbrales y GET "
        "/health probados manualmente por curl, todos devolviendo el shape "
        "esperado.",
        "Las 4 vistas del dashboard se probaron con Playwright (Chromium headless) "
        "contra el servidor real: se navegó el listado, el detalle, la "
        "configuración de umbrales y el estado del sistema, sin errores de "
        "consola del navegador.",
        "Persistencia de umbrales verificada de forma rigurosa: se editó un rango "
        "desde el formulario, se confirmó el mensaje de éxito, y se recargó la "
        "página completa (forzando un GET fresco, sin cache de TanStack Query) — "
        "el valor editado seguía persistido, confirmando que el cambio quedó "
        "guardado en Redis y no era solo estado optimista del cliente.",
    ])

    doc.add_heading("5.1 Incidencia de entorno (no relacionada con el código de esta fase)", level=2)
    doc.add_paragraph(
        "scripts/run_regression_test.py falla en este entorno local por un "
        "conflicto de carga de la DLL nativa de TensorFlow al reimportarse en un "
        "segundo proceso de Python (probable interferencia de Norton Antivirus con "
        "la carga de bibliotecas nativas) — el fallo ocurre en scripts/"
        "_audit_common.py, código de Fase 3-6 no modificado en esta fase, y "
        "persiste incluso revirtiendo los cambios de la Fase 8. Se verificó el "
        "comportamiento equivalente reproduciendo el mismo caso contra el servidor "
        "vivo (ver arriba), con match exacto contra el valor de referencia."
    )


def build_readme_docker(doc: Document) -> None:
    doc.add_heading("6. Cambios en README.md y docker_config/docker-compose.yml", level=1)
    add_bullets(doc, [
        "README.md: /dashboard -> /frontend en el árbol de arquitectura; sección "
        "'5. Dashboard' reescrita con los comandos reales (cd api && uvicorn "
        "app.scoring.main:app --reload --port 8001, luego cd frontend && "
        "cp .env.example .env && npm install && npm run dev), aclarando que el "
        "frontend consume app.scoring (puerto 8001) y no api/app/main.py "
        "(puerto 8000, requiere Supabase).",
        "docker-compose.yml: servicio dashboard -> frontend, volumen "
        "../dashboard -> ../frontend, agrega VITE_API_URL como variable de "
        "entorno y --host al comando npm run dev (para que Vite escuche en "
        "0.0.0.0 dentro del contenedor), elimina el puerto 3000 (no había nada "
        "sirviendo ahí).",
    ])


def build_como_correr(doc: Document) -> None:
    doc.add_heading("7. Cómo correr", level=1)
    add_bullets(doc, [
        "Redis: real (docker run -p 6379:6379 redis:alpine) o "
        "SCORING_FAKE_REDIS=1 para desarrollo sin Docker.",
        "API: cd api && uvicorn app.scoring.main:app --reload --port 8001.",
        "Frontend: cd frontend && cp .env.example .env && npm install && npm run dev "
        "(sirve en http://localhost:5173).",
        "Verificación manual de persistencia de umbrales: editar un rango en la "
        "vista de configuración, guardar, y confirmar con curl -X PUT ... seguido "
        "de curl GET /config/umbrales por fuera del navegador.",
    ])


def main() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    doc = Document()
    doc.add_heading("Fase 8 — Dashboard web (UEBA)", level=0)
    doc.add_paragraph(
        "Informe de decisiones, implementación y validación del dashboard web que "
        "visualiza el riesgo por usuario y permite ajustar los umbrales de acción "
        "del sistema, consumiendo la API de scoring en tiempo real de la Fase 7."
    )

    build_introduccion(doc)
    build_decisiones(doc)
    build_backend(doc)
    build_frontend(doc)
    build_verificacion(doc)
    build_readme_docker(doc)
    build_como_correr(doc)

    doc.save(DOC_PATH)
    print(f"Informe generado: {DOC_PATH}")


if __name__ == "__main__":
    main()
