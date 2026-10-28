"""Adapter RF-19: construye data/clue_combinado.json combinando el dataset
original CLUE-LDS (data/clue.json, JSON-lines; datos reales de la plataforma
hBOX, seudonimizados, no sintéticos) con los eventos capturados en Postgres (tabla eventos_crudos, ver
api/app/scoring/sql/005_create_eventos_crudos.sql y
docs/general/rf19_captura_eventos_crudos.md).

Por qué existe: docs/general/diagnostico_adapter_rf19_pipeline.md concluyó
que Fase1-6 no soporta inyección incremental sin tocar los notebooks, y que
la única vía sin editarlos es reprocesar el pipeline completo sobre un
archivo con la misma forma que clue.json que incluya lo real capturado. Este
script solo construye y valida ese archivo — no corre ningún notebook.

Concatenación simple, sin deduplicar, pero CON filtro de eventos que no son
captura real de un agente (sesión 2026-10-06, ver
docs/analysis/sesion_higiene_pipeline_20261006.md). eventos_crudos recibe todo
lo que llega a POST /eventos, incluidos tests, smoke tests, demos con guion y
replays de CLUE-LDS hechos por run_regression_test.py; meterlos al
reentrenamiento ensucia los datos (y los replays duplican eventos que ya están
en clue.json). Criterio, en motivo_exclusion(): se excluye un evento si
  1. su time es <= FIN_CLUE_LDS: es un replay de clue.json, no captura nueva;
  2. el uid empieza con un PREFIJOS_FIXTURE (test-, smoketest-);
  3. el uid es solo numérico ($UID de Git Bash colado en un script de prueba);
  4. el uid está en UIDS_EXCLUIDOS (verificación manual y demos con guion).
No se borra nada de la base: el filtro solo decide qué entra al archivo.

Fuera de alcance (deliberado): no hay lógica de umbral de volumen mínimo
para disparar esto (eso es tarea del scheduler), no se toca eventos_crudos
(solo lectura), no se modifica ningún notebook.
"""
from __future__ import annotations

import json
import os
import shutil
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.pool import NullPool

REPO_DIR = Path(__file__).resolve().parent.parent
CLUE_PATH = REPO_DIR / "data" / "clue.json"
OUTPUT_PATH = REPO_DIR / "data" / "clue_combinado.json"

COPY_BUFFER_SIZE = 16 * 1024 * 1024
LINE_COUNT_CHUNK_SIZE = 16 * 1024 * 1024
SAMPLE_SIZE = 20

load_dotenv(REPO_DIR / ".env")
SUPABASE_DB_URL = os.getenv("SUPABASE_DB_URL")

EXPECTED_FIELDS = {
    "id": int,
    "time": str,
    "uid": str,
    "uidType": str,
    "type": str,
    "params": dict,
}
# Presentes siempre como key en el payload capturado, pero pueden ser None:
OPTIONAL_FIELDS = ("location", "role", "isLocalIP")

# Último día de CLUE-LDS (2017-07-07 a 2022-09-29, ver CLAUDE.md).
FIN_CLUE_LDS = "2022-09-29T23:59:59Z"
PREFIJOS_FIXTURE = ("test-", "smoketest-")
UIDS_EXCLUIDOS = {
    "agentid-verify-uid",  # verificación manual de agent_id (RF 2.3)
    "ensayo-pep",          # scripts/ensayo_demo_pep.py
    "demo-pfi",            # scripts/demo_exfil.py y demás escenas de la demo
    "usuario-normal-demo",        # scripts/caso_bajo_riesgo.py
    "demo-conexion-red",          # scripts/caso_conexion_red.py
    "demo-canal-no-monitoreado",  # scripts/caso_app_no_monitoreada.py
}


def motivo_exclusion(payload: dict) -> str | None:
    """None si el evento entra a clue_combinado.json; si no, el motivo."""
    uid = str(payload.get("uid", ""))
    # ISO-8601 en UTC con Z: la comparación de strings respeta el orden temporal.
    if str(payload.get("time", "")) <= FIN_CLUE_LDS:
        return "replay de CLUE-LDS (time dentro del período del dataset)"
    if uid.startswith(PREFIJOS_FIXTURE):
        return "uid de test/smoke test"
    if uid.isdigit():
        return "uid numérico ($UID de Git Bash)"
    if uid in UIDS_EXCLUIDOS:
        return "uid de verificación manual o demo"
    return None


def filtrar_payloads(payloads: list[dict]) -> list[dict]:
    """Aplica motivo_exclusion e imprime cuántas filas se descartan por uid."""
    conservados, excluidos = [], {}
    for payload in payloads:
        motivo = motivo_exclusion(payload)
        if motivo is None:
            conservados.append(payload)
        else:
            clave = (payload.get("uid"), motivo)
            excluidos[clave] = excluidos.get(clave, 0) + 1
    for (uid, motivo), n in sorted(excluidos.items(), key=lambda kv: str(kv[0][0])):
        print(f"  excluido: {uid} ({n} filas) -> {motivo}")
    return conservados


def get_engine() -> Engine:
    """Conexión mínima de un solo uso. No reutiliza history_store.get_engine()
    (scripts/ no importa api/) ni su pool_size=2/max_overflow=3 (pensado para
    un servidor con requests concurrentes) — acá alcanza una sola conexión.
    """
    if not SUPABASE_DB_URL:
        raise RuntimeError("SUPABASE_DB_URL no configurada (.env)")
    return create_engine(
        SUPABASE_DB_URL,
        poolclass=NullPool,
        connect_args={"connect_timeout": 10},
    )


def fetch_eventos_crudos_payloads(engine: Engine) -> list[dict]:
    """Solo lectura sobre eventos_crudos, ordenado por id (orden real de
    llegada, mismo criterio que ya usa scripts/extract_user_events.py para
    clue.json). Tabla chica hoy -> fetch completo sin streaming; si crece a
    escala de clue.json, migrar a stream_results=True/fetchmany (no
    implementado acá, fuera de alcance de esta sesión).
    """
    with engine.connect() as conn:
        rows = conn.execute(
            text("SELECT payload FROM eventos_crudos ORDER BY id")
        ).all()
    return [row[0] for row in rows]


def contar_lineas(path: Path) -> int:
    """Cuenta saltos de línea en modo binario por chunks, sin cargar el
    archivo entero en memoria."""
    total = 0
    with open(path, "rb") as f:
        while True:
            chunk = f.read(LINE_COUNT_CHUNK_SIZE)
            if not chunk:
                break
            total += chunk.count(b"\n")
    return total


def copiar_clue_original(output_f) -> None:
    """Copia byte a byte, sin reparsear/reserializar: a 50M+ líneas,
    json.loads/json.dumps sería mucho más lento y arriesga drift de formato
    (orden de keys, espaciado) contra el archivo original."""
    with open(CLUE_PATH, "rb") as clue_f:
        shutil.copyfileobj(clue_f, output_f, length=COPY_BUFFER_SIZE)


def append_eventos_crudos(output_f, payloads: list[dict]) -> None:
    for payload in payloads:
        output_f.write(json.dumps(payload, ensure_ascii=False).encode("utf-8"))
        output_f.write(b"\n")


def construir_clue_combinado(payloads: list[dict]) -> int:
    """Escribe data/clue_combinado.json y devuelve el offset de bytes donde
    empieza el bloque nuevo (agregado de eventos_crudos), para poder
    validarlo después sin re-escanear los 14.8GB de clue.json."""
    with open(OUTPUT_PATH, "wb") as output_f:
        copiar_clue_original(output_f)
        # output_f es write-only ("wb"), no se puede releer de ahí: se chequea
        # el último byte de la fuente (clue.json) en vez del destino.
        with open(CLUE_PATH, "rb") as clue_f:
            clue_f.seek(-1, os.SEEK_END)
            ultimo_byte = clue_f.read(1)
        if ultimo_byte != b"\n":
            output_f.write(b"\n")
        offset = output_f.tell()
        append_eventos_crudos(output_f, payloads)
    return offset


def validar_muestra_eventos_nuevos(offset: int, expected_count: int) -> None:
    with open(OUTPUT_PATH, "rb") as f:
        f.seek(offset)
        bloque_nuevo = f.read()

    lineas = [l for l in bloque_nuevo.split(b"\n") if l]
    assert len(lineas) == expected_count, (
        f"Bloque nuevo tiene {len(lineas)} líneas, se esperaban {expected_count}"
    )

    if len(lineas) <= SAMPLE_SIZE * 2:
        muestra = lineas
    else:
        muestra = lineas[:SAMPLE_SIZE] + lineas[-SAMPLE_SIZE:]

    for i, linea in enumerate(muestra):
        record = json.loads(linea.decode("utf-8"))
        for campo, tipo in EXPECTED_FIELDS.items():
            assert campo in record, f"Línea muestra {i}: falta campo '{campo}'"
            assert isinstance(record[campo], tipo), (
                f"Línea muestra {i}: campo '{campo}' es {type(record[campo])}, se esperaba {tipo}"
            )
        for campo in OPTIONAL_FIELDS:
            assert campo in record, f"Línea muestra {i}: falta key opcional '{campo}' (debe estar presente, aunque sea None)"

    print(f"Validadas {len(muestra)} líneas de muestra del bloque nuevo ({len(lineas)} líneas totales agregadas).")


def origen_reentrenamiento() -> str:
    """R-6 (docs/revision_modelos_20261028/32_promocion_real.md): PFI_ORIGEN_REENTRENAMIENTO=clue entrena solo con
    CLUE (dominio nube) sin mezclar la telemetria de host del agente; default "combinado" = comportamiento de siempre.
    Un pipeline propio para el dominio host (otro set de artefactos) es decision de arquitectura del autor (P-03)."""
    origen = os.environ.get("PFI_ORIGEN_REENTRENAMIENTO", "combinado").strip().lower() or "combinado"
    if origen not in ("combinado", "clue"):
        raise ValueError(f"PFI_ORIGEN_REENTRENAMIENTO invalido: {origen!r} (combinado|clue)")
    return origen


def main() -> None:
    engine = None
    if origen_reentrenamiento() == "clue":
        leidos = []
        print("PFI_ORIGEN_REENTRENAMIENTO=clue: no se suman eventos_crudos (solo dominio CLUE).")
    else:
        engine = get_engine()
        leidos = fetch_eventos_crudos_payloads(engine)
    print(f"eventos_crudos: {len(leidos)} filas leídas.")
    payloads = filtrar_payloads(leidos)
    print(f"eventos_crudos: {len(payloads)} filas conservadas tras el filtro de fixtures/replays.")

    print("Contando líneas de data/clue.json (puede tardar ~20-30s)...")
    clue_line_count = contar_lineas(CLUE_PATH)
    print(f"data/clue.json: {clue_line_count} líneas.")

    expected_total = clue_line_count + len(payloads)

    print(f"Construyendo {OUTPUT_PATH}...")
    offset = construir_clue_combinado(payloads)

    total_final = contar_lineas(OUTPUT_PATH)
    assert total_final == expected_total, (
        f"clue_combinado.json tiene {total_final} líneas, se esperaban {expected_total} "
        f"({clue_line_count} de clue.json + {len(payloads)} de eventos_crudos)"
    )

    validar_muestra_eventos_nuevos(offset, len(payloads))

    print("=== RESUMEN ===")
    print(f"clue.json:            {clue_line_count} líneas")
    print(f"eventos_crudos:       {len(payloads)} filas (de {len(leidos)} leídas)")
    print(f"clue_combinado.json:  {total_final} líneas -> {OUTPUT_PATH}")
    print("Decisión: concatenación simple, sin dedup; fixtures, demos y replays de CLUE-LDS filtrados (ver motivo_exclusion).")
    print("Pendiente manual: en scripts/Fase1_analisis.ipynb, cambiar")
    print("  DATA_PATH = Path('../data/clue.json')")
    print("por")
    print("  DATA_PATH = Path('../data/clue_combinado.json')")
    print("y correr Fase1-6 completo (minutos-horas de cómputo) — no se ejecuta en esta sesión, queda a criterio del autor.")

    if engine is not None:
        engine.dispose()


if __name__ == "__main__":
    main()
