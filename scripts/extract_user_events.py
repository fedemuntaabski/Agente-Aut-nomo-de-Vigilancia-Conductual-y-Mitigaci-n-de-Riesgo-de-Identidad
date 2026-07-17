"""Extrae, de data/clue.json (14.8GB, JSON-lines), el historial completo de
los uids usados en el test de regresión de la Fase 7, ordenado por `id`.
Usa DuckDB para no tener que cargar el archivo entero en memoria. Solo
lectura sobre el dataset crudo — no modifica nada.

Importante: se ordena por `id` (contador secuencial del archivo original),
NO por `time`. Varios eventos comparten el mismo segundo exacto, y ordenar
por `time` deja esos empates en un orden distinto al del archivo original
(rompe el orden real de llegada) — se comprobó que esto desalinea los chunks
de 50 eventos de la secuencia LSTM contra los que usó Fase 3/6, y `id` es la
única columna que reproduce el orden real.
"""
import json
from pathlib import Path

import duckdb

REPO_DIR = Path(__file__).resolve().parent.parent
CLUE_PATH = REPO_DIR / "data" / "clue.json"
OUTPUT_DIR = REPO_DIR / "reports" / "score_hibrido" / "regresion_fase7"

REGRESSION_TEST_UIDS = [
    "big-maroon-lynx-radiocontroller",
    "digital-harlequin-possum-procuratorfiscal",
    "structural-teal-starfish-homeeconomist",
]


def extract_uid_events(uid: str) -> None:
    # read_json_auto infiere el esquema a partir de una muestra del archivo y
    # se salta la columna 'location' (rara: solo aparece en algunos eventos
    # tipo login_failed). Se fuerza el esquema explícitamente, con
    # params/location como JSON crudo para no depender de qué claves haya en
    # cada registro.
    con = duckdb.connect()
    query = f"""
        SELECT id, time, uid, uidType, type, params, location, role, isLocalIP
        FROM read_json(
            '{CLUE_PATH.as_posix()}',
            format='newline_delimited',
            columns={{
                id: 'BIGINT', time: 'TIMESTAMP', uid: 'VARCHAR', uidType: 'VARCHAR',
                type: 'VARCHAR', params: 'JSON', location: 'JSON', role: 'VARCHAR', isLocalIP: 'BOOLEAN'
            }}
        )
        WHERE uid = ?
        ORDER BY id
    """
    df = con.execute(query, [uid]).fetchdf()

    out_path = OUTPUT_DIR / f"{uid}.jsonl"
    with open(out_path, "w", encoding="utf-8") as f:
        for _, row in df.iterrows():
            record = row.to_dict()
            record["time"] = record["time"].isoformat() + "Z"
            for key in ("params", "location"):
                raw_value = record.get(key)
                record[key] = json.loads(raw_value) if raw_value is not None else None
            f.write(json.dumps(record, default=str) + "\n")

    print(f"{uid}: {len(df)} eventos -> {out_path}")


if __name__ == "__main__":
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    for uid in REGRESSION_TEST_UIDS:
        extract_uid_events(uid)
