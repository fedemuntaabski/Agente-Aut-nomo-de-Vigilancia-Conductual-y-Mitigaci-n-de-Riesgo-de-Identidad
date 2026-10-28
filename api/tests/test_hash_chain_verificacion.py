"""RNF-09: la verificacion de la cadena de hashes de eventos_crudos (scripts/verify_hash_chain.py) detecta una
ruptura y marca como no verificable todo lo posterior. Sin Postgres: la conexion se simula con las filas tal como
las devolveria el SELECT (mismo algoritmo que el trigger, compute_row_hash)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
from backfill_hash_chain import GENESIS_HASH, compute_row_hash  # noqa: E402
from verify_hash_chain import verify_uid  # noqa: E402

UID = "test-hash"


def _cadena(n=5):
    filas, prev = [], GENESIS_HASH
    for i in range(1, n + 1):
        fila = {"id": i, "ts_text": f"2026-10-28 10:0{i}:00+00", "tipo_evento": "file_accessed",
                "payload_text": f'{{"id": {i}}}', "created_at_text": f"2026-10-28 10:0{i}:01+00", "prev_hash": prev}
        fila["row_hash"] = compute_row_hash(i, fila["created_at_text"], UID, fila["ts_text"], fila["tipo_evento"],
                                            fila["payload_text"], prev)
        filas.append(fila)
        prev = fila["row_hash"]
    return filas


class _Conn:
    def __init__(self, filas):
        self.filas = filas

    def execute(self, *_a, **_k):
        return self

    def mappings(self):
        return self

    def all(self):
        return self.filas


def test_cadena_intacta_verifica():
    assert verify_uid(_Conn(_cadena()), UID) == []


def test_payload_alterado_rompe_la_cadena_y_lo_posterior_no_es_verificable():
    filas = _cadena()
    filas[2]["payload_text"] = '{"id": 999}'
    errores = verify_uid(_Conn(filas), UID)
    assert "id=3: RUPTURA" in errores[0]
    assert [e.split(": ")[1] for e in errores[1:]] == ["no verificable (posterior a una ruptura)"] * 2


def test_fila_borrada_rompe_la_cadena():
    filas = _cadena()
    del filas[1]
    errores = verify_uid(_Conn(filas), UID)
    assert errores and "id=3: RUPTURA" in errores[0]
