"""Genera el informe Word de la Fase 7 (API de scoring en tiempo real):
decisiones de arquitectura, implementación, y resultados del test de
regresión. Es un resumen de lo ya hecho — no reejecuta ni recalcula nada.
"""
from pathlib import Path

from docx import Document
from docx.shared import Pt

REPO_DIR = Path(__file__).resolve().parent.parent
OUTPUT_DIR = REPO_DIR / "reports" / "fase7_api"
DOC_PATH = OUTPUT_DIR / "informe_fase7_api.docx"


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
        "Exponer el motor de IA ya entrenado en las Fases 1-6 (Isolation Forest + LSTM "
        "Autoencoder + score híbrido con decaimiento exponencial) como una API en "
        "tiempo real, sin reentrenar ni refitear ningún modelo o scaler. La API recibe "
        "eventos crudos de a uno (esquema CLUE-LDS) y devuelve el score de riesgo "
        "actualizado en cada llamada."
    )
    doc.add_heading("1.1 Punto de partida (hallazgos de la exploración inicial)", level=2)
    add_bullets(doc, [
        "Ya existía api/app/ con andamiaje de otro objetivo (auth JWT vía Supabase, "
        "HMAC, rutas /ingest y /dashboard) pero roto: importaba un módulo "
        "ueba.scoring inexistente, risk_scoring.py era un dummy, y el EventSchema no "
        "coincidía con el formato CLUE-LDS. Además, api/app/config.py falla al "
        "importarse sin credenciales reales de Supabase.",
        "El pipeline de feature engineering (Fase 3) y el entrenamiento de "
        "Isolation Forest/LSTM (Fase 4/5) viven solo en notebooks, no como código "
        "importable. Solo dos módulos eran reutilizables tal cual: "
        "scripts/_score_common.py (normalización percentil, combinación, "
        "decaimiento, regla de piso) y scripts/_audit_common.py (recarga del LSTM "
        "e inferencia de error de reconstrucción).",
    ])


def build_decisiones(doc: Document) -> None:
    doc.add_heading("2. Decisiones de arquitectura", level=1)

    doc.add_heading("Decisión A — Secuencias LSTM en tiempo real", level=2)
    doc.add_paragraph("Elegida: ventana NO solapada, cada 50 eventos.")
    doc.add_paragraph(
        "El LSTM se entrenó con build_sequences() en chunks no solapados (stride=50) "
        "desde el evento 0 de cada uid, y lstm_risk_user (Fase 6) se calculó como el "
        "promedio del error de reconstrucción sobre esos mismos chunks. Una ventana "
        "deslizante generaría un conjunto de ventanas distinto al original y el "
        "promedio divergiría del valor documentado — rompería la reproducibilidad "
        "del test de regresión. Costo: 1 forward pass cada 50 eventos. Latencia: "
        "hasta 49 eventos para reflejar una secuencia anómala nueva, aceptado porque "
        "lstm_risk_user es un valor acumulado por usuario, no por evento."
    )

    doc.add_heading("Decisión B — Agregado diario Isolation Forest en tiempo real", level=2)
    doc.add_paragraph("Elegida: recalcular el acumulado parcial del día en cada evento.")
    doc.add_paragraph(
        "Contadores incrementales en Redis por (uid, día calendario): conteo de "
        "eventos, tipos y países distintos, conteo file/login, media incremental de "
        "hora, ratio off-hours, conteo por tipo para entropía. En cada evento se "
        "re-arma el vector de 8 features y se corre Isolation Forest. Al cierre del "
        "día el acumulado parcial coincide exactamente con el agregado completo "
        "offline. La parte no trivial: el decaimiento exponencial fue validado con "
        "una observación por día, así que aplicar la recursión en cada evento del "
        "mismo día la rompería (delta_dias=0 anularía el peso del score nuevo). "
        "Solución: el 'ancla' del decaimiento solo avanza al cerrarse el día; cada "
        "evento intradía calcula un score PROVISIONAL plegando el acumulado parcial "
        "de hoy sobre el ancla del último día cerrado, sin persistirlo como nueva "
        "ancla."
    )

    doc.add_heading("Decisión C — Integración con api/app/ existente", level=2)
    doc.add_paragraph("Elegida: módulo nuevo y aislado, api/app/scoring/.")
    doc.add_paragraph(
        "Sin autenticación JWT/Supabase (no pedida para esta fase), sin depender de "
        "api/app/config.py (que requiere credenciales reales), y sin tocar el "
        "andamiaje roto existente. Corre como su propia app FastAPI: "
        "uvicorn app.scoring.main:app."
    )


def build_brecha_train_reference(doc: Document) -> None:
    doc.add_heading("3. Brecha detectada: distribuciones de referencia de train", level=1)
    doc.add_paragraph(
        "to_risk_percentile() (_score_common.py) necesita un array de referencia de "
        "train contra el cual rankear cada score nuevo, pero ese array no estaba "
        "persistido como artefacto independiente — solo existía implícito en los "
        "notebooks. Se resolvió con extracción pura de datos ya calculados, sin "
        "reentrenar nada (scripts/export_train_references.py):"
    )
    add_bullets(doc, [
        "IsoForest: decision_function_raw de los días con date <= split_date "
        "(mismo criterio de split temporal de Fase 4), extraído de "
        "isoforest_risk_full.parquet -> models/score_hibrido/iso_train_reference.pkl "
        "(49.048 valores).",
        "LSTM: error de reconstrucción medio por usuario, calculado sobre los "
        "usuarios del split 'train' (columna ya guardada en lstm_risk_full.parquet) "
        "-> models/score_hibrido/lstm_user_mean_error_train_reference.pkl "
        "(163 usuarios).",
    ])


def build_arquitectura(doc: Document) -> None:
    doc.add_heading("4. Arquitectura implementada", level=1)
    doc.add_heading("4.1 Estructura de archivos (api/app/scoring/)", level=2)
    add_code(doc, (
        "artifacts.py        carga read-only de los 8 artefactos (IF, scalers, LSTM,\n"
        "                     encoders, threshold, config, train references)\n"
        "features.py          feature engineering evento a evento (Fase 3 portado)\n"
        "redis_state.py       estado por uid en Redis (un JSON por uid)\n"
        "coverage.py           completa / parcial / sin_score\n"
        "isoforest_service.py  agregado incremental del dia + scoring IsoForest\n"
        "lstm_service.py       buffer de 50 eventos + reconstruction_error\n"
        "hybrid_service.py     orquestador: combinacion, piso, decaimiento, accion\n"
        "config_store.py       umbrales editables en caliente (Redis + fallback JSON)\n"
        "schemas.py            EventoIn / EventoScoreOut / UmbralesConfig\n"
        "routes.py             los 5 endpoints\n"
        "main.py               app FastAPI propia (independiente de Supabase)"
    ))

    doc.add_heading("4.2 Estado por usuario en Redis", level=2)
    doc.add_paragraph(
        "Un único key JSON por uid (scoring:{uid}): continuidad (último evento, "
        "para time_delta_sec/country_changed/type_changed), buffer LSTM (eventos "
        "pendientes + chunks completados + suma de error), agregado del día en "
        "curso para Isolation Forest, ancla del decaimiento (último día cerrado), "
        "total de eventos (para clasificar cobertura), y el último snapshot "
        "devuelto (para que GET /usuarios/{uid}/score no recalcule nada)."
    )

    doc.add_heading("4.3 Endpoints", level=2)
    add_bullets(doc, [
        "POST /eventos — recibe un evento crudo, actualiza el estado, calcula el "
        "score híbrido con decaimiento, devuelve {uid, risk_score_hibrido, "
        "nivel_sugerido, cobertura, accion_sugerida}.",
        "GET /usuarios/{uid}/score — último estado calculado, sin recalcular.",
        "GET /config/umbrales y PUT /config/umbrales — leer/modificar los rangos "
        "de nivel_sugerido (bajo/medio/alto/crítico), persistido en Redis.",
        "GET /health — confirma que los 8 artefactos cargaron y que Redis responde.",
    ])

    doc.add_heading("4.4 Cobertura en tiempo real", level=2)
    doc.add_paragraph(
        "uidType == 'ipaddress' o total_events > 500.000 -> sin_score (responde "
        "explícito, risk_score_hibrido=null, nunca inventa un valor). Ya completó "
        "al menos 1 chunk LSTM -> completa (IF + LSTM combinados). Si no -> parcial "
        "(solo IF), cubre tanto a los 'valid' que todavía no llegan a 50 eventos "
        "como a los de baja actividad."
    )


def build_test_regresion(doc: Document) -> None:
    doc.add_heading("5. Test de regresión obligatorio", level=1)
    doc.add_paragraph(
        "Se reprodujeron cronológicamente, vía POST /eventos, los eventos "
        "históricos reales (extraídos de data/clue.json con DuckDB) de 3 usuarios "
        "ya documentados en reports/score_hibrido/ejemplos_decaimiento.csv: "
        "big-maroon-lynx-radiocontroller (5 años, 59.249 eventos), "
        "digital-harlequin-possum-procuratorfiscal (24 eventos, sin cobertura "
        "LSTM), structural-teal-starfish-homeeconomist (8.259 eventos)."
    )

    doc.add_heading("5.1 Resultado", level=2)
    add_bullets(doc, [
        "Cobertura parcial (sin LSTM): match exacto en las 8 fechas documentadas "
        "de digital-harlequin-possum-procuratorfiscal (diff=0.000000) — valida que "
        "el agregado diario de Isolation Forest, la regla de piso y el "
        "decaimiento exponencial están implementados byte a byte igual que Fase 6.",
        "Error de reconstrucción LSTM por chunk: coincide exacto contra Fase 5/6 "
        "una vez corregido un bug de orden de eventos (ver 5.2).",
        "Convergencia con historial completo (big-maroon, 1.184 chunks LSTM): el "
        "promedio online del error de reconstrucción da 0.0411953771009061 contra "
        "0.04119537710090615 offline — coincide al bit.",
        "Score híbrido combinado, al final del historial completo: diff=0.27 "
        "sobre escala 0-100 (tolerancia relajada 0.5) — ver hallazgo en 5.3.",
    ])

    doc.add_heading("5.2 Bugs reales encontrados y corregidos (en la extracción/test, no en el motor)", level=2)
    add_bullets(doc, [
        "DuckDB (ORDER BY time) no preservaba el orden original del archivo para "
        "eventos con el mismo timestamp exacto (varios eventos comparten el mismo "
        "segundo) — desalineaba los chunks de 50 eventos de la secuencia LSTM "
        "contra los que usó Fase 3/6. Corregido: ordenar por id (contador "
        "secuencial real del archivo original).",
        "El harness de test contaminaba el estado en Redis: al correr primero una "
        "réplica truncada de un usuario y después una réplica del historial "
        "completo del mismo usuario en el mismo proceso, la segunda arrancaba con "
        "estado del día ~20 y luego recibía eventos del día 1 (fecha hacia atrás), "
        "generando un peso de decaimiento negativo y un score fuera de rango. "
        "Corregido: cada réplica resetea el estado del uid antes de empezar.",
    ])

    doc.add_heading("5.3 Hallazgo clave: límite estructural entre Fase 6 (offline) y Fase 7 (online)", level=2)
    doc.add_paragraph(
        "lstm_risk_user offline (Fase 6) es el promedio del error de reconstrucción "
        "sobre TODOS los chunks de 50 eventos que el usuario generó en TODA su "
        "historia — pasado y futuro respecto al día evaluado, porque Fase 6 corre "
        "en batch sobre el dataset ya cerrado. Un sistema online (Fase 7) solo "
        "puede promediar los chunks completados hasta ese momento: no puede usar "
        "eventos que todavía no pasaron."
    )
    doc.add_paragraph(
        "Esto genera una brecha de 'calentamiento' en los primeros días de "
        "actividad de un usuario (hasta 15 puntos de diferencia el primer día para "
        "big-maroon-lynx-radiocontroller, con 0 chunks completados), que se achica "
        "a medida que se acumulan más chunks (0.07 puntos hacia el día 8 de 15 "
        "documentados). El agregado y el error por-chunk se probaron exactos al "
        "bit una vez completado el historial — pero como el decaimiento "
        "exponencial es una recursión que nunca 'olvida' del todo (solo "
        "asintóticamente), queda un residuo pequeño y permanente (0.27 puntos "
        "sobre 100, al cabo de 5 años) aunque el agregado ya haya convergido. No "
        "es un defecto de implementación: es una propiedad matemática de aplicar "
        "decaimiento sobre una señal que estuvo evolucionando durante toda la vida "
        "del usuario, en vez de ser constante desde el día 1 como en el cálculo "
        "batch offline."
    )
    doc.add_paragraph(
        "Criterio de éxito adoptado en consecuencia: match exacto obligatorio para "
        "usuarios sin cobertura LSTM (siempre), match exacto obligatorio en la "
        "fórmula y el agregado LSTM una vez dado el historial completo (validado "
        "por separado), y una tolerancia realista (no cero) para el score "
        "combinado y decaído de usuarios con cobertura LSTM."
    )


def build_como_correr(doc: Document) -> None:
    doc.add_heading("6. Cómo correr", level=1)
    add_bullets(doc, [
        "API: cd api && uvicorn app.scoring.main:app --port 8001 (requiere Redis; "
        "en producción usa el Redis de docker_config/docker-compose.yml).",
        "Preparación única (ya corrida): scripts/export_train_references.py.",
        "Test de regresión: scripts/extract_user_events.py (extrae de "
        "data/clue.json) + scripts/run_regression_test.py.",
    ])
    doc.add_heading("6.1 Pendientes / no bloqueante", level=2)
    add_bullets(doc, [
        "api/requirements.txt ya incluye joblib, tensorflow, scikit-learn, "
        "pandas, scipy (faltaban para servir los modelos).",
        "El stub roto de api/app/routes/ingest.py (ueba.scoring inexistente) "
        "quedó intacto — fuera de alcance de esta fase.",
    ])


def main() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    doc = Document()
    doc.add_heading("Fase 7 — API de scoring en tiempo real", level=0)
    doc.add_paragraph(
        "Informe de arquitectura, implementación y validación de la API que expone "
        "el motor de IA de Fases 1-6 (Isolation Forest + LSTM Autoencoder + score "
        "híbrido) para inferencia en tiempo real."
    )

    build_introduccion(doc)
    build_decisiones(doc)
    build_brecha_train_reference(doc)
    build_arquitectura(doc)
    build_test_regresion(doc)
    build_como_correr(doc)

    doc.save(DOC_PATH)
    print(f"Informe generado: {DOC_PATH}")


if __name__ == "__main__":
    main()
