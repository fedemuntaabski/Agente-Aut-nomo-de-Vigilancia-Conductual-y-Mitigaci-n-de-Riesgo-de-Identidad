"""RNF-14: update_state (WATCH/MULTI/EXEC optimista) no pierde escrituras con eventos concurrentes del mismo uid.

El _InMemoryRedis de los tests no simula conflictos (watch es no-op). Aca se usa un Redis de juguete con versiones
por clave: execute() falla con WatchError si otra escritura cambio la clave despues del WATCH, igual que Redis real.
"""
import threading

import pytest
import redis

from app.scoring import redis_state


class _RedisVersionado:
    def __init__(self):
        self.datos, self.version, self.lock, self.conflictos = {}, {}, threading.Lock(), 0

    def pipeline(self, transaction=True):
        return _Pipe(self)


class _Pipe:
    def __init__(self, r):
        self.r, self.vista, self.pendiente = r, {}, []

    def watch(self, key):
        with self.r.lock:
            self.vista[key] = self.r.version.get(key, 0)

    def get(self, key):
        with self.r.lock:
            return self.r.datos.get(key)

    def multi(self):
        pass

    def set(self, key, value):
        self.pendiente.append((key, value))

    def sadd(self, key, *values):  # SET de uids (redis_state.UIDS_KEY): no participa del conflicto
        pass

    def execute(self):
        with self.r.lock:
            if any(self.r.version.get(k, 0) != v for k, v in self.vista.items()):
                self.r.conflictos += 1
                raise redis.WatchError("conflicto")
            for k, v in self.pendiente:
                self.r.datos[k] = v
                self.r.version[k] = self.r.version.get(k, 0) + 1

    def reset(self):
        self.vista, self.pendiente = {}, []


@pytest.fixture
def r(monkeypatch):
    fake = _RedisVersionado()
    monkeypatch.setattr(redis_state, "get_redis_client", lambda: fake)
    monkeypatch.setattr(redis_state.time, "sleep", lambda s: None)
    return fake


def _sumar(estado):
    n = estado.total_events
    threading.Event().wait(0.0005)  # ensancha la ventana entre GET y SET para forzar conflictos
    estado.total_events = n + 1
    return estado


def test_escrituras_concurrentes_del_mismo_uid_no_se_pierden(r):
    hilos, por_hilo = 8, 25
    errores = []

    def trabajar():
        for _ in range(por_hilo):
            try:
                redis_state.update_state("u-concurrente", _sumar, max_retries=1000)
            except Exception as e:  # pragma: no cover - solo si el test falla
                errores.append(e)

    ts = [threading.Thread(target=trabajar) for _ in range(hilos)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert not errores
    assert redis_state._deserialize(r.datos[redis_state._redis_key("u-concurrente")]).total_events == hilos * por_hilo
    assert r.conflictos > 0  # hubo conflictos reales y se resolvieron con reintentos


def test_agota_reintentos_con_conflicto_permanente(r, monkeypatch):
    monkeypatch.setattr(_Pipe, "execute", lambda self: (_ for _ in ()).throw(redis.WatchError("siempre")))
    with pytest.raises(RuntimeError, match="3 intentos"):
        redis_state.update_state("u-conflicto", _sumar, max_retries=3)
