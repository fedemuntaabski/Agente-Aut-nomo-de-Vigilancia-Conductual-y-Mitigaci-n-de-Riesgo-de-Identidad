"""Recolección de señales locales y traducción al vocabulario de eventos del motor.

DECISIÓN DE DISEÑO CENTRAL: el modelo fue entrenado sobre CLUE-LDS, cuyo
vocabulario (`data/feature/type_encoding.pkl`, 44 tipos) es de eventos de
colaboración/archivos y NO incluye un tipo "proceso ejecutado". Un `type` fuera
de ese vocabulario queda sin codificar y el motor lo descarta de la secuencia
LSTM (`api/app/scoring/features.py`). Por eso cada señal del sistema operativo se
traduce al tipo más cercano del vocabulario entrenado, según esta tabla:

    archivo creado           -> file_created
    archivo modificado       -> file_written
    archivo renombrado       -> file_renamed
    archivo borrado          -> file_deleted
    proceso iniciado         -> app_enabled
    proceso terminado        -> app_disabled
    conexion de red saliente -> public_share_accessed
    arranque del agente      -> login_successful
    parada del agente        -> logout_occured

La fila de red es la traducción más aproximada de las nueve: el vocabulario
CLUE-LDS es de colaboración de archivos (Nextcloud/ownCloud), no de telemetría
de red, así que no existe un tipo nativo de "conexión saliente". Se eligió
`public_share_accessed` por ser, de los 44 tipos entrenados, el que más se
acerca semánticamente a "acceso a un recurso externo/compartido" — decisión de
diseño documentada, no un tipo "correcto" oculto en el vocabulario.

Los tres colectores funcionan por sondeo comparando snapshots consecutivos, sin
dependencias externas. Un agente productivo usaría notificaciones del sistema
(ReadDirectoryChangesW para archivos, ETW o WMI para procesos): el sondeo puede
perder operaciones que ocurran y se deshagan entre dos ciclos, y es la razón por
la que `--poll-interval` debe ser menor que la pausa del escenario de demo.

Las lecturas de archivo no generan señal: Windows no las notifica sin un driver
de filtro, fuera del alcance de esta PoC.
"""
from __future__ import annotations

import getpass
import ipaddress
import itertools
import logging
import os
import socket
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable

import psutil

from agent.process_filter import (
    NETWORK_SCOPE_MARKED,
    _normalized_account_name,
    matches_process_filter,
)

logger = logging.getLogger("agent.collectors")

FILE_CREATED = "file_created"
FILE_WRITTEN = "file_written"
FILE_RENAMED = "file_renamed"
FILE_DELETED = "file_deleted"
PROCESS_STARTED = "app_enabled"
PROCESS_ENDED = "app_disabled"
NETWORK_CONNECTION = "public_share_accessed"
SESSION_STARTED = "login_successful"
SESSION_ENDED = "logout_occured"


@dataclass(frozen=True)
class Signal:
    """Señal local ya traducida al vocabulario del motor."""

    event_type: str
    params: dict[str, str]
    dedup_key: str


class Debouncer:
    """Colapsa señales repetidas y limita el caudal total.

    Sin el tope de caudal, una ráfaga de actividad podría superar los 50 eventos
    (umbral de cobertura LSTM del motor) en segundos y volver el score de la
    demostración impredecible.
    """

    def __init__(self, window_sec: float, max_events_per_minute: int) -> None:
        self._window_sec = window_sec
        self._max_per_minute = max_events_per_minute
        self._last_seen: dict[str, float] = {}
        self._recent: list[float] = []

    def allow(self, signal: Signal) -> bool:
        now = time.monotonic()
        last = self._last_seen.get(signal.dedup_key)
        if last is not None and now - last < self._window_sec:
            return False

        self._recent = [t for t in self._recent if now - t < 60.0]
        if len(self._recent) >= self._max_per_minute:
            logger.warning("Tope de %d eventos/minuto alcanzado, se descarta %s",
                           self._max_per_minute, signal.event_type)
            return False

        self._last_seen[signal.dedup_key] = now
        self._recent.append(now)
        return True


@dataclass(frozen=True)
class _FileState:
    size: int
    mtime_ns: int


class FileSystemCollector:
    """Detecta altas, bajas, modificaciones y renombres en la carpeta vigilada.

    Un renombre se infiere cuando en el mismo ciclo desaparece un archivo y
    aparece otro con el mismo tamaño; de lo contrario se reporta como alta y
    baja separadas.
    """

    def __init__(self, watch_dir: Path, carpeta: str | None = None) -> None:
        self._watch_dir = watch_dir
        # Etiqueta relativa a DEMO_ROOT, nunca ruta absoluta. Dato informativo opcional (P-85).
        self._extra = {"carpeta": carpeta} if carpeta else {}
        self._inaccesible = False
        try:
            self._known = self._snapshot()
        except PermissionError:
            # Mismo caso que poll(): la carpeta ya puede estar denegada al
            # arrancar el agente (enforcement de una corrida anterior sin
            # revertir). No crashear el arranque completo por esto.
            self._known = {}
            self._reportar_inaccesible(
                "Sin acceso a %s al arrancar: la denegacion del enforcement alcanza tambien "
                "al agente. No se detectan cambios de archivos hasta revertirla", self._watch_dir)
        except OSError as exc:
            self._known = {}
            self._reportar_inaccesible("No se pudo inspeccionar %s al arrancar: %s", self._watch_dir, exc)

    def _snapshot(self) -> dict[str, _FileState]:
        snapshot: dict[str, _FileState] = {}
        for entry in os.scandir(self._watch_dir):
            if not entry.is_file():
                continue
            try:
                stat = entry.stat()
            except OSError as exc:
                logger.debug("No se pudo leer %s: %s", entry.path, exc)
                continue
            snapshot[entry.name] = _FileState(size=stat.st_size, mtime_ns=stat.st_mtime_ns)
        return snapshot

    def _reportar_inaccesible(self, mensaje: str, *args) -> None:
        """Un fallo de acceso a la carpeta persiste hasta que se lo revierta: se
        reporta al entrar en ese estado y no en cada ciclo de sondeo."""
        if self._inaccesible:
            return
        self._inaccesible = True
        logger.error(mensaje, *args)

    def poll(self) -> list[Signal]:
        try:
            current = self._snapshot()
        except PermissionError:
            # Esperado tras el enforcement: la denegacion se aplica al principal
            # actual, que es tambien el que corre el agente.
            self._reportar_inaccesible(
                "Sin acceso a %s: la denegacion del enforcement alcanza tambien al agente. "
                "No se detectan cambios de archivos hasta revertirla", self._watch_dir)
            return []
        except OSError as exc:
            self._reportar_inaccesible("No se pudo inspeccionar %s: %s", self._watch_dir, exc)
            return []

        if self._inaccesible:
            self._inaccesible = False
            logger.info("Se recupero el acceso a %s", self._watch_dir)

        added = [name for name in current if name not in self._known]
        removed = [name for name in self._known if name not in current]
        modified = [name for name in current
                    if name in self._known and current[name] != self._known[name]]

        signals = self._pair_renames(added, removed, current)
        signals += [Signal(FILE_CREATED, {"file": name, **self._extra}, f"created:{name}") for name in added]
        signals += [Signal(FILE_DELETED, {"file": name, **self._extra}, f"deleted:{name}") for name in removed]
        signals += [Signal(FILE_WRITTEN, {"file": name, **self._extra}, f"written:{name}") for name in modified]

        self._known = current
        return signals

    def _pair_renames(self, added: list[str], removed: list[str],
                      current: dict[str, _FileState]) -> list[Signal]:
        """Empareja altas y bajas del mismo tamaño. Muta `added`/`removed`
        quitando los nombres consumidos."""
        signals: list[Signal] = []
        for new_name in list(added):
            size = current[new_name].size
            match = next((old for old in removed if self._known[old].size == size), None)
            if match is None:
                continue
            added.remove(new_name)
            removed.remove(match)
            signals.append(Signal(FILE_RENAMED, {"file": new_name, "anterior": match, **self._extra},
                                  f"renamed:{match}->{new_name}"))
        return signals


def _padre_de(proc: psutil.Process | None) -> dict[str, str]:
    """Nombre del proceso padre como param opcional (P-85): un proceso que ya termino, o sin permiso de lectura, no
    trae la clave. El evento se emite igual."""
    try:
        padre = proc.parent() if proc is not None else None
        nombre = padre.name() if padre is not None else None
    except (psutil.Error, OSError):
        return {}
    return {"padre": nombre} if isinstance(nombre, str) and nombre else {}


def _es_herramienta_msys(proc: psutil.Process) -> bool:
    """Herramienta de Git Bash/MSYS/Cygwin (`...\\usr\\bin\\sleep.exe`) sin padre vivo. El fork+exec de MSYS deja
    el ppid apuntando a un proceso intermedio que ya termino, asi que la cadena de padres no llega al shell; esas
    herramientas solo se lanzan desde un shell (medido el 08/12: 76 de las 91 senales que quedaban eran sleep.exe)."""
    try:
        partes = [p.lower() for p in Path(proc.exe()).parts]
    except (psutil.Error, OSError, AttributeError, TypeError, ValueError):
        return False
    return (len(partes) >= 3 and partes[-3:-1] == ["usr", "bin"]
            and any(raiz in parte for parte in partes[:-3] for raiz in ("git", "msys", "cygwin")))


def _pids_propios() -> frozenset[int]:
    """PID del agente y de sus ancestros (el lanzador del venv, el shell que lo arranco)."""
    pids = {os.getpid()}
    try:
        pids.update(p.pid for p in psutil.Process(os.getpid()).parents())
    except (psutil.Error, OSError):
        pass
    return frozenset(pids)


class ProcessCollector:
    """Detecta procesos iniciados y terminados comparando snapshots de PIDs.

    `denylist` excluye procesos de sistema/ruido de fondo conocidos (ver
    agent/config.py:DEFAULT_PROCESS_NOISE_DENYLIST) que aparecen/desaparecen
    sin accion deliberada del usuario e inflan total_events, agotando el
    umbral de Accion 1 en 1-2 min de background noise (medido en ensayo).
    Mismo
    shape que AppAccessCollector (agent/collectors.py:255-296), invertido:
    excluir en vez de incluir.

    `coalesce_names` (ver agent/config.py:DEFAULT_PROCESS_COALESCE_LIST) es una
    segunda lista, mas blanda: no mutea, colapsa. Un nombre ahi emite
    `app_enabled` solo cuando pasa de no correr a correr, y `app_disabled` solo
    cuando deja de correr del todo; el churn intermedio (decenas de hijos con
    el mismo nombre en Chromium) no emite nada. Los nombres fuera de la lista
    conservan exactamente el comportamiento per-PID. La denylist se aplica
    antes, en `_snapshot`, asi que un nombre en ambas listas queda muteado.

    Limitaciones conocidas de la coalescencia, documentadas a proposito:
      - si el navegador YA corria cuando arranco el agente, la transicion de
        arranque ocurrio antes y no hay `app_enabled`; el cierre posterior si
        emite `app_disabled` (el estado se siembra del snapshot inicial). Lo
        que se preserva es "abrio el navegador durante la sesion monitoreada",
        que es la unica version del hecho que el agente puede afirmar.
      - un navegador con proceso de fondo persistente (msedge.exe con startup
        boost, Chrome con "seguir ejecutando apps en segundo plano") nunca
        vuelve a cuenta 0: ese nombre queda mudo, o sea degenera al
        comportamiento de la denylist para ese caso.
    """

    # Polls consecutivos con la cuenta en 0 antes de emitir `app_disabled`.
    # `_snapshot` se traga a proposito psutil.Error/OSError y descarta ese PID
    # (ver su comentario): sin histeresis, un fallo de lectura sobre el ULTIMO
    # PID del navegador fabricaria un par app_disabled+app_enabled - un evento
    # inventado, peor que uno perdido. Absorbe tambien el caso "el navegador se
    # reinicia entero entre dos polls".
    COALESCE_ZERO_POLLS = 2

    # Niveles de ancestros que se recorren para decidir si un proceso corre "dentro de una consola".
    CONSOLE_MAX_DEPTH = 8
    # Polls con el nombre ausente antes de cerrar un grupo de consola. Mas largo que COALESCE_ZERO_POLLS: en una
    # consola las herramientas se alternan (git, rg, python, sleep) y cada nombre falta unos segundos entre una
    # vuelta y la siguiente; con 2 polls la primera version dejaba pasar el 31 % de las senales (10_ruido_procesos.md).
    CONSOLE_ZERO_POLLS = 10

    def __init__(self, denylist: tuple[str, ...], procesos: list[psutil.Process],
                 *, coalesce_names: tuple[str, ...] = (), console_parents: tuple[str, ...] = (),
                 propios: frozenset[int] | None = None) -> None:
        self._denylist = tuple(name.lower() for name in denylist)
        self._coalesce = frozenset(name.lower() for name in coalesce_names)
        # Item 9 (docs/evaluacion_comparticion_20261209/10_ruido_procesos.md): un proceso cuyo ancestro es un shell
        # o consola se coalesce por nombre, igual que un navegador. La actividad de consola del operador (git, rg,
        # python efimero) emitia ~2 senales por segundo y llevaba el dia a critico sin accion sobre los datos. Una
        # consola abierta desde el escritorio se sigue reportando por PID: lo que se colapsa es lo que corre adentro.
        self._console_parents = frozenset(name.lower() for name in console_parents)
        # El agente y sus ancestros no cuentan para los grupos de consola: corren desde antes del arranque y nunca
        # se reportan, pero si contaran, python.exe quedaria siempre activo y un python efimero (el auxiliar de
        # scripts/demo_exfil.py) no emitiria su par de eventos.
        self._propios = propios if propios is not None else (_pids_propios() if console_parents else frozenset())
        self._known = self._snapshot(procesos)
        por_pid = {proc.pid: proc for proc in procesos}
        self._consola: dict[int, str] = {
            pid: name for pid, name in self._known.items()
            if self._es_de_consola(pid, name, por_pid.get(pid))
        }
        self._consola_activo: dict[str, str] = {
            name.lower(): name for pid, name in self._consola.items() if pid not in self._propios
        }
        self._consola_zero_polls: dict[str, int] = {}
        # Sembrado del snapshot inicial: un navegador ya abierto arranca como
        # activo, asi no genera un `app_enabled` espurio y su cierre si emite.
        # Clave normalizada a minusculas, valor = nombre tal cual se observo
        # (es el que viaja en params, y al emitir `app_disabled` el proceso ya
        # no existe para volver a leerlo).
        self._coalesce_activo: dict[str, str] = {
            name.lower(): name for name in self._known.values()
            if name.lower() in self._coalesce
        }
        self._coalesce_zero_polls: dict[str, int] = {}

    def _snapshot(self, procesos: list[psutil.Process]) -> dict[int, str]:
        # No se usa attrs=[...] en el snapshot compartido (ver main.py:run()):
        # process_iter(attrs=[...]) hace el fetch de esos atributos ANTES de
        # yieldear cada proceso, y solo atrapa NoSuchProcess internamente -
        # un OSError crudo (ej. WinError 87 de Windows por un proceso que
        # cambia de estado a mitad de lectura) escaparia del try/except de
        # abajo porque ocurre en el "for", no en el cuerpo del loop. Por eso
        # se itera bare y se leen los atributos a mano, ya protegidos.
        snapshot: dict[int, str] = {}
        for proc in procesos:
            try:
                name = proc.name() or "desconocido"
                if name.lower() in self._denylist:
                    continue
                snapshot[proc.pid] = name
            except (psutil.Error, OSError) as exc:
                logger.debug("Proceso no accesible durante snapshot: %s", exc)
                continue
        return snapshot

    def poll(self, procesos: list[psutil.Process]) -> list[Signal]:
        current = self._snapshot(procesos)
        por_pid = {proc.pid: proc for proc in procesos}
        for pid, name in current.items():
            if pid not in self._known and self._es_de_consola(pid, name, por_pid.get(pid)):
                self._consola[pid] = name
        signals = [
            Signal(PROCESS_STARTED, {"process": name, **_padre_de(por_pid.get(pid))}, f"start:{pid}")
            for pid, name in current.items()
            if pid not in self._known and name.lower() not in self._coalesce and pid not in self._consola
        ]
        signals += [
            Signal(PROCESS_ENDED, {"process": name}, f"end:{pid}")
            for pid, name in self._known.items()
            if pid not in current and name.lower() not in self._coalesce and pid not in self._consola
        ]
        signals += self._poll_coalesced(current, por_pid)
        signals += self._poll_consola(current, por_pid)
        self._consola = {pid: name for pid, name in self._consola.items() if pid in current}
        self._known = current
        return signals

    def _es_de_consola(self, pid: int, name: str, proc: psutil.Process | None) -> bool:
        """Algun ancestro (hasta CONSOLE_MAX_DEPTH) es un shell o consola. Se decide una vez, al ver el PID por
        primera vez. Un navegador queda en su propia coalescencia, y un ancestro ilegible corta la busqueda (el
        proceso se reporta por PID, como antes: ante la duda no se pierde senal)."""
        if not self._console_parents or proc is None or name.lower() in self._coalesce:
            return False
        try:
            actual = proc.parent()
            if actual is None:
                return _es_herramienta_msys(proc)
            for _ in range(self.CONSOLE_MAX_DEPTH):
                if actual is None:
                    return False
                if actual.name().lower() in self._console_parents:
                    return True
                actual = actual.parent()
        except (psutil.Error, OSError):
            return False
        return False

    def _poll_consola(self, current: dict[int, str], por_pid: dict[int, psutil.Process]) -> list[Signal]:
        """Igual que _poll_coalesced, sobre los procesos de consola (sin los del propio agente)."""
        if not self._console_parents:
            return []
        presentes: dict[str, str] = {
            name.lower(): name for pid, name in current.items()
            if pid in self._consola and pid not in self._propios
        }
        signals: list[Signal] = []
        for clave, nombre in presentes.items():
            self._consola_zero_polls.pop(clave, None)
            if clave not in self._consola_activo:
                self._consola_activo[clave] = nombre
                pid = next(p for p, n in current.items()
                           if p in self._consola and p not in self._propios and n.lower() == clave)
                signals.append(Signal(PROCESS_STARTED, {"process": nombre, **_padre_de(por_pid.get(pid))},
                                      f"consola:start:{clave}"))
        for clave in list(self._consola_activo):
            if clave in presentes:
                continue
            ausencias = self._consola_zero_polls.get(clave, 0) + 1
            self._consola_zero_polls[clave] = ausencias
            if ausencias < self.CONSOLE_ZERO_POLLS:
                continue
            nombre = self._consola_activo.pop(clave)
            self._consola_zero_polls.pop(clave, None)
            signals.append(Signal(PROCESS_ENDED, {"process": nombre}, f"consola:end:{clave}"))
        return signals

    def _poll_coalesced(self, current: dict[int, str], por_pid: dict[int, psutil.Process]) -> list[Signal]:
        """Una señal por transicion de nombre, no por PID. Las cuentas se
        derivan del snapshot en cada poll -- sin contador paralelo que pueda
        desincronizarse y dejar un nombre mudo para siempre."""
        presentes: dict[str, str] = {
            name.lower(): name for name in current.values()
            if name.lower() in self._coalesce
        }

        signals: list[Signal] = []
        for clave, nombre in presentes.items():
            self._coalesce_zero_polls.pop(clave, None)
            if clave not in self._coalesce_activo:
                self._coalesce_activo[clave] = nombre
                pid = next(p for p, n in current.items() if n.lower() == clave)
                signals.append(Signal(PROCESS_STARTED, {"process": nombre, **_padre_de(por_pid.get(pid))},
                                      f"proc_group:start:{clave}"))

        for clave in list(self._coalesce_activo):
            if clave in presentes:
                continue
            ausencias = self._coalesce_zero_polls.get(clave, 0) + 1
            self._coalesce_zero_polls[clave] = ausencias
            if ausencias < self.COALESCE_ZERO_POLLS:
                continue
            nombre = self._coalesce_activo.pop(clave)
            self._coalesce_zero_polls.pop(clave, None)
            signals.append(Signal(PROCESS_ENDED, {"process": nombre},
                                  f"proc_group:end:{clave}"))
        return signals


class AppAccessCollector:
    """Observa arranque/cierre de ejecutables de una allowlist de VIGILANCIA
    (no de bloqueo): compresores, clientes de sync a la nube, FTP/SFTP, email
    — herramientas tipicamente asociadas a exfiltracion. Lista separada de
    `process_markers` (que identifica al proceso de demo para terminarlo).

    Reusa `PROCESS_STARTED`/`PROCESS_ENDED` (`app_enabled`/`app_disabled`)
    porque es la unica traduccion valida al vocabulario CLUE-LDS (ver
    docstring del modulo): un `type` nuevo quedaria sin codificar y el motor
    lo descartaria, volviendo la señal inutil para el scoring.

    Señal ADICIONAL a `ProcessCollector`, no lo reemplaza: si un ejecutable de
    esta lista corre, ambos colectores lo reportan (dedup_key distinto), asi
    que se envian dos eventos para la misma apertura de proceso real.
    Aceptado como limitacion conocida de esta ronda (ver
    docs/agente/arquitectura_agent.md) en vez de acoplar este colector a
    `ProcessCollector` para deduplicar entre ellos.

    No cubre "intentos de acceso a sistemas" en el sentido de autenticacion
    contra otros hosts/recursos corporativos: eso requeriria integrarse con
    logs de autenticacion (Windows Security Event Log, IAM), fuera de alcance
    de esta ronda.
    """

    def __init__(self, app_markers: tuple[str, ...], procesos: list[psutil.Process]) -> None:
        self._markers = tuple(marker.lower() for marker in app_markers)
        self._known = self._snapshot(procesos)

    def _snapshot(self, procesos: list[psutil.Process]) -> dict[int, str]:
        # Ver comentario en ProcessCollector._snapshot: sin attrs en
        # process_iter para que el try/except de abajo cubra de verdad la
        # lectura de .name().
        snapshot: dict[int, str] = {}
        for proc in procesos:
            try:
                name = proc.name() or ""
                if name.lower() in self._markers:
                    snapshot[proc.pid] = name
            except (psutil.Error, OSError) as exc:
                logger.debug("Proceso no accesible durante snapshot de apps: %s", exc)
                continue
        return snapshot

    def poll(self, procesos: list[psutil.Process]) -> list[Signal]:
        current = self._snapshot(procesos)
        signals = [
            Signal(PROCESS_STARTED, {"process": name, "categoria": "app_vigilada"}, f"app_access:start:{pid}")
            for pid, name in current.items() if pid not in self._known
        ]
        signals += [
            Signal(PROCESS_ENDED, {"process": name, "categoria": "app_vigilada"}, f"app_access:end:{pid}")
            for pid, name in self._known.items() if pid not in current
        ]
        self._known = current
        return signals


def _nombre_proceso(pid: int) -> dict[str, str]:
    """Nombre del proceso de una conexion, param opcional (P-85): si ya termino, solo queda el pid."""
    try:
        return {"process": psutil.Process(pid).name()}
    except (psutil.Error, OSError):
        return {}


MAX_ARCHIVOS_ABIERTOS = 10


def archivos_abiertos(pid: int, raiz: Path | None, hoy=None) -> list[dict]:
    """3d (param opcional `archivos_abiertos`): archivos bajo `raiz` (DEMO_ROOT) que el proceso de la conexion tiene
    abiertos, con su antiguedad en dias desde la creacion. La API (exposicion_service) lo usa para "contenido que ya
    existia". Solo ve lo abierto al momento del sondeo; sin permiso o sin archivos, lista vacia."""
    if raiz is None:
        return []
    hoy = hoy or datetime.now().date()
    try:
        abiertos = psutil.Process(pid).open_files()
        base = Path(raiz).resolve()
    except (psutil.Error, OSError):
        return []
    out = []
    for f in abiertos:
        try:
            p = Path(f.path).resolve()
            p.relative_to(base)
            creado = datetime.fromtimestamp(p.stat().st_ctime).date()
        except (ValueError, OSError):
            continue
        out.append({"file": p.name, "dias": (hoy - creado).days})
    return out[:MAX_ARCHIVOS_ABIERTOS]


class NetworkCollector:
    """Detecta conexiones salientes ESTABLISHED, en uno de dos modos.

    `scope=NETWORK_SCOPE_MARKED` (default): acota el alcance a los mismos
    `process_markers` que ya usa el enforcement (`Enforcer._terminate_marked_processes`)
    en vez de barrer todas las conexiones del sistema: menos ruido (procesos
    ajenos al escenario de riesgo quedan afuera), pero la señal de red queda
    atada a que la señal de proceso ya haya marcado sospechoso — no es un
    sensor de red independiente.

    `scope=NETWORK_SCOPE_ALL`: recorre las conexiones de TODOS los procesos
    del usuario actual (mismo filtro de exclusión de PID propio y de otros
    usuarios), sin depender de `process_markers`. Cubre "intentos de acceso a
    recursos de red" como señal independiente, a costa de más ruido/volumen
    (cualquier proceso legítimo con tráfico saliente genera señal) y de
    requerir en Windows privilegios para ver conexiones de algunos procesos
    ajenos (ya cubierto por el `except ... AccessDenied` existente). El tope
    global de eventos/minuto del `Debouncer` (ver `main.py`) absorbe el peor
    caso de volumen en ambos modos.
    """

    def __init__(self, process_markers: tuple[str, ...], procesos: list[psutil.Process],
                scope: str = NETWORK_SCOPE_MARKED, raiz: Path | None = None) -> None:
        self._markers = process_markers
        self._raiz = raiz  # DEMO_ROOT: archivos abiertos por el proceso de la conexion (3d)
        self._scope = scope
        self._own_user = _normalized_account_name(getpass.getuser())
        self._own_pid = os.getpid()
        self._known = self._snapshot(procesos)

    def _matched_pids(self, procesos: list[psutil.Process]) -> list[int]:
        # Ver comentario en ProcessCollector._snapshot: process_iter(attrs=[...])
        # dispara la lectura de cmdline() (via ReadProcessMemory en Windows)
        # ANTES del yield, y solo NoSuchProcess queda atrapado ahi adentro -
        # un OSError (ej. WinError 87, proceso que cambia de estado a mitad
        # de la lectura) escapaba del try/except de abajo porque ocurria en
        # el propio "for", no en el cuerpo del loop. Sitio real del crash
        # reportado. Se itera bare y se leen los atributos a mano.
        pids: list[int] = []
        for proc in procesos:
            try:
                if matches_process_filter(proc, self._own_pid, self._own_user,
                                          self._markers, self._scope):
                    pids.append(proc.pid)
            except (psutil.Error, OSError) as exc:
                logger.debug("Proceso no accesible durante barrido de red: %s", exc)
                continue
        return pids

    def _snapshot(self, procesos: list[psutil.Process]) -> set[tuple[int, str, int]]:
        conexiones: set[tuple[int, str, int]] = set()
        for pid in self._matched_pids(procesos):
            try:
                for conn in psutil.Process(pid).net_connections(kind="inet"):
                    if conn.status == psutil.CONN_ESTABLISHED and conn.raddr:
                        conexiones.add((pid, conn.raddr.ip, conn.raddr.port))
            except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess, OSError) as exc:
                logger.debug("Proceso %s no accesible al leer conexiones: %s", pid, exc)
                continue
        return conexiones

    def poll(self, procesos: list[psutil.Process]) -> list[Signal]:
        try:
            current = self._snapshot(procesos)
        except (psutil.Error, OSError) as exc:
            logger.error("No se pudo leer conexiones de red: %s", exc)
            return []

        added = current - self._known
        self._known = current
        senales = []
        for pid, ip, port in added:
            params = {"pid": str(pid), "ip_remota": ip, "puerto_remoto": str(port), **_nombre_proceso(pid)}
            abiertos = archivos_abiertos(pid, self._raiz)
            if abiertos:
                params["archivos_abiertos"] = abiertos
            senales.append(Signal(NETWORK_CONNECTION, params, f"net:{pid}:{ip}:{port}"))
        return senales


class EventFactory:
    """Construye el payload de POST /eventos a partir de una señal.

    El motor sólo consume uid, uidType, time, type y location.countryCode; el
    resto de los campos se completan para respetar el contrato de `EventoIn`.
    """

    def __init__(self, uid: str, agent_id: str, country_provider: Callable[[], str],
                 time_provider: Callable[[], datetime] | None = None,
                 is_local_ip_provider: Callable[[], bool] | None = None) -> None:
        self._uid = uid
        self._agent_id = agent_id
        self._country_provider = country_provider
        self._time_provider = time_provider or _reloj_real
        self._is_local_ip_provider = is_local_ip_provider or detect_real_is_local_ip
        self._ids = itertools.count(int(time.time()))

    def build(self, signal: Signal) -> dict:
        return {
            "id": next(self._ids),
            "time": self._time_provider().strftime("%Y-%m-%dT%H:%M:%SZ"),
            "uid": self._uid,
            "uidType": "name",  # 'ipaddress' haria que el motor descarte el evento
            "type": signal.event_type,
            # agent_id (identidad del proceso agente, distinta de uid) viaja
            # dentro de params: EventoIn.params ya acepta cualquier key sin
            # schema interno, asi que no requiere tocar EventoIn ni migrar SQL.
            "params": {**signal.params, "agent_id": self._agent_id},
            "location": {"countryCode": self._country_provider()},
            "role": None,
            "isLocalIP": self._is_local_ip_provider(),
        }


ART_UTC_OFFSET_HORAS = 3  # ART = UTC-3, sin horario de verano


def _reloj_real() -> datetime:
    return datetime.now(timezone.utc)


def base_simulada(hora_art: int, ahora: datetime | None = None) -> datetime:
    """Instante UTC del mismo día que `ahora`, con la hora local argentina
    forzada a `hora_art` (minutos y segundos en cero)."""
    if not 0 <= hora_art <= 23:
        raise ValueError(f"hora simulada fuera de rango 0..23: {hora_art}")
    ahora = ahora or _reloj_real()
    return ahora.replace(hour=(hora_art + ART_UTC_OFFSET_HORAS) % 24,
                         minute=0, second=0, microsecond=0)


def time_provider(hora_art: int | None) -> Callable[[], datetime]:
    """Reloj con el que se sellan los eventos. Sin `hora_art` es el reloj real
    (comportamiento por defecto).

    Con `hora_art` se calcula UNA vez un desplazamiento fijo y se aplica a cada
    lectura: la hora queda clavada en la simulada pero los minutos y segundos
    siguen corriendo, así los eventos quedan ordenados y `time_delta_sec` (que
    alimenta al LSTM) conserva los intervalos reales. Es la contraparte temporal
    de `resolve_country`: un valor declarado para que la demo no dependa del
    entorno de ejecución.

    Si esa hora todavía no llegó hoy (en UTC), se usa la del día anterior: la
    API rechaza con 422 eventos con más de 5 min de futuro (EventoIn), y el
    agente descarta esos rechazos, así que corriendo antes de la hora simulada
    se perdían todos los eventos."""
    if hora_art is None:
        return _reloj_real
    inicio = _reloj_real()
    base = base_simulada(hora_art, inicio)
    if base > inicio:
        base -= timedelta(days=1)
    desfase = base - inicio
    return lambda: _reloj_real() + desfase


def resolve_country(configured: str, override_file: Path) -> str:
    """País declarado por el agente. El archivo de override permite simular una
    IP de salida en otro país durante la demo (un agente productivo lo
    resolvería desde su IP pública)."""
    try:
        override = override_file.read_text(encoding="utf-8").strip().upper()
    except FileNotFoundError:
        return configured
    except OSError as exc:
        logger.error("No se pudo leer %s: %s", override_file, exc)
        return configured
    return override[:2] if len(override) >= 2 else configured


def country_provider(configured: str, override_file: Path) -> Callable[[], str]:
    """País con el que se declara cada evento. Contraparte espacial de
    `time_provider`.

    Avisa cuando el país declarado cambia, no en cada evento: el archivo de
    override sobrevive en disco entre corridas, así que sin este aviso el agente
    seguiría declarando un país simulado sin dejar rastro en el log."""
    ultimo: str | None = None

    def resolver() -> str:
        nonlocal ultimo
        pais = resolve_country(configured, override_file)
        if pais != ultimo:
            if pais != configured:
                logger.warning("Pais SIMULADO: los eventos se declaran desde %s por %s, "
                               "no desde el configurado (%s)", pais, override_file, configured)
            elif ultimo is not None:
                logger.info("Pais declarado de vuelta en el configurado (%s)", configured)
            ultimo = pais
        return pais

    return resolver


RANGOS_RED_PRIVADA = (
    ipaddress.ip_network("10.0.0.0/8"),
    ipaddress.ip_network("172.16.0.0/12"),
    ipaddress.ip_network("192.168.0.0/16"),
)


def detect_real_is_local_ip() -> bool:
    """IP local real vs. red corporativa: no existe en el proyecto un rango de
    red corporativa configurado, así que se usa RFC1918 (10/8, 172.16/12,
    192.168/16) como criterio de "red local". Fail-open (True) si no se puede
    enumerar ninguna interfaz: mismo criterio que el resto del agente."""
    try:
        interfaces = psutil.net_if_addrs()
    except OSError:
        return True
    for direcciones in interfaces.values():
        for direccion in direcciones:
            if direccion.family != socket.AF_INET:
                continue
            try:
                ip = ipaddress.ip_address(direccion.address)
            except ValueError:
                continue
            if ip.is_loopback:
                continue
            if any(ip in rango for rango in RANGOS_RED_PRIVADA):
                return True
    return False


def resolve_is_local_ip(override_file: Path) -> bool:
    """isLocalIP declarado por el agente. Contraparte booleana de
    `resolve_country`: el archivo de override permite simular estar fuera de la
    red corporativa durante la demo; sin override, se calcula de verdad
    (`detect_real_is_local_ip`)."""
    try:
        override = override_file.read_text(encoding="utf-8").strip().lower()
    except FileNotFoundError:
        return detect_real_is_local_ip()
    except OSError as exc:
        logger.error("No se pudo leer %s: %s", override_file, exc)
        return detect_real_is_local_ip()
    if override in ("false", "0", "no"):
        return False
    if override in ("true", "1", "si", "yes"):
        return True
    return detect_real_is_local_ip()


def is_local_ip_provider(override_file: Path) -> Callable[[], bool]:
    """isLocalIP con el que se declara cada evento. Misma lógica de aviso de
    cambio que `country_provider`: sin esto, el agente seguiría declarando un
    valor simulado sin dejar rastro en el log."""
    ultimo: bool | None = None

    def resolver() -> bool:
        nonlocal ultimo
        valor = resolve_is_local_ip(override_file)
        if valor != ultimo:
            if valor is False:
                logger.warning("isLocalIP SIMULADO en False por %s: los eventos se declaran "
                               "fuera de la red corporativa", override_file)
            elif ultimo is not None:
                logger.info("isLocalIP de vuelta al valor real calculado (True)")
            ultimo = valor
        return valor

    return resolver
