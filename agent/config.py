"""Configuración del agente PEP: valores por defecto seguros + overrides por CLI/env.

`DEMO_ROOT` acota por diseño qué rutas puede tocar el enforcement: `deny_folder`
sólo actúa sobre rutas que resuelven dentro de esa raíz, así un error de tipeo en
`--protected-path` no puede denegar el acceso a una carpeta arbitraria del sistema.
"""
from __future__ import annotations

import getpass
import logging
import os
import platform
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

from agent.api_client import es_url_loopback, exigir_https_fuera_de_loopback

load_dotenv()

logger = logging.getLogger("agent.config")


def _resolve_demo_root() -> Path:
    """`AGENT_DEMO_ROOT` override, con guardas: esta raiz acota el blast
    radius de acciones irreversibles (ver docstring del modulo), asi que no
    puede relajarse por un typo silencioso. Sin la env var, comportamiento
    identico al default historico."""
    raw = os.getenv("AGENT_DEMO_ROOT")
    if not raw:
        return Path("C:/PFI_DEMO")
    override = Path(raw)
    if not override.is_absolute():
        raise ValueError(
            f"AGENT_DEMO_ROOT debe ser un path absoluto, recibido: {raw!r}"
        )
    logger.warning(
        "DEMO_ROOT override por AGENT_DEMO_ROOT: %s (default: C:/PFI_DEMO)", override
    )
    return override


DEMO_ROOT = _resolve_demo_root()
DEFAULT_WATCH_DIR = DEMO_ROOT / "confidencial"
DEFAULT_PROTECTED_PATH = DEMO_ROOT / "confidencial"
DEFAULT_ACL_BACKUP = DEMO_ROOT / "acl_backup.txt"
DEFAULT_SUSPENDED_STATE = DEMO_ROOT / "suspended_procesos.json"
DEFAULT_EVENT_BUFFER_PATH = DEMO_ROOT / "event_buffer.jsonl"

# 127.0.0.1, no "localhost": en Windows, resolver "localhost" contra un
# proceso local cuesta ~1-2s (intenta IPv6 antes de caer a IPv4) -- ver
# docs/contexto/configuracion.md.
DEFAULT_API_URL = "http://127.0.0.1:8001"
DEFAULT_COUNTRY = "AR"
DEFAULT_PROCESS_MARKERS = ("demo_exfil",)
DEFAULT_API_KEY_ENV = "SCORING_AGENT_KEY"

# Allowlist de VIGILANCIA (no de bloqueo) para AppAccessCollector: ejecutables
# tipicamente asociados a exfiltracion. Separada de DEFAULT_PROCESS_MARKERS,
# que identifica al proceso de demo para terminarlo.
DEFAULT_APP_MARKERS = (
    "7z.exe", "winrar.exe", "peazip.exe",
    "dropbox.exe", "onedrive.exe", "googledrivesync.exe", "megasync.exe",
    "filezilla.exe", "winscp.exe", "psftp.exe",
    "outlook.exe", "thunderbird.exe",
)

# Denylist de ruido de fondo para ProcessCollector: servicios/procesos de
# sistema que aparecen/desaparecen sin accion deliberada del usuario e
# inflan total_events, agotando el umbral de Accion 1 (UMBRAL_USUARIO_NUEVO_
# TOTAL_EVENTS, api/app/scoring/hybrid_service.py) en 1-2 min de background
# noise (medido en ensayo). Mismo shape que DEFAULT_APP_MARKERS, invertido (excluir en vez
# de incluir).
DEFAULT_PROCESS_NOISE_DENYLIST = (
    "svchost.exe", "explorer.exe", "dllhost.exe", "runtimebroker.exe",
    "searchindexer.exe", "searchapp.exe", "conhost.exe", "dwm.exe",
    "taskhostw.exe", "wmiprvse.exe", "backgroundtaskhost.exe",
    "sihost.exe", "ctfmon.exe", "textinputhost.exe",
)

# Lista de COALESCENCIA para ProcessCollector: apps multiproceso que corren
# decenas de hijos con el mismo nombre (renderer/GPU/utility de Chromium) y
# los reciclan constantemente. Distinta de la denylist de arriba: no mutea el
# nombre, lo colapsa a una señal por transicion no-corria->corre y otra por
# corre->dejo de correr. Asi "el usuario abrio el navegador" se sigue
# reportando y desaparece solo el churn intermedio, que no es accion del
# usuario. La denylist se aplica ANTES (en _snapshot): un nombre en ambas
# listas queda muteado, la denylist gana.
#
# Motivo: la denylist cubre ruido de sistema (svchost.exe-clase) pero no
# procesos de navegador del mismo usuario/sesion - medido el 2026-09-09: brave.exe
# aporto 5 de 13 eventos en 90.2s, ~2.3 min para agotar umbral_aprendizaje.
# Filtrar por dueño de sesion ya se evaluo y rechazo antes: tapaba señal legitima.
#
# python.exe NO va aca y no debe agregarse: el agente mismo corre como
# python.exe, asi que su cuenta nunca baja a 0, y scripts/demo_exfil.py
# (_lanzar_auxiliar) depende de un python.exe efimero para aportar el par
# app_enabled/app_disabled sin el cual la demo no llega a nivel 'alto'.
# Hay un test que fija esto (agent/tests/test_collectors_snapshot.py).
DEFAULT_PROCESS_COALESCE_LIST = (
    "chrome.exe", "brave.exe", "firefox.exe", "msedge.exe",
    "opera.exe", "vivaldi.exe",
)

# Item 9 (docs/evaluacion_comparticion_20261209/10_ruido_procesos.md): shells y consolas cuyos DESCENDIENTES
# se coalescen por nombre en ProcessCollector. La consola misma, abierta desde el escritorio, se sigue reportando
# por PID; lo que corre adentro (git, rg, python efimero, ~2 senales por segundo medidas el 08/12) emite un
# app_enabled al aparecer el nombre y un app_disabled al desaparecer. AGENT_COALESCER_CONSOLA=0 lo apaga.
DEFAULT_PROCESS_CONSOLE_PARENTS = (
    "bash.exe", "sh.exe", "cmd.exe", "powershell.exe", "pwsh.exe",
    "windowsterminal.exe", "openconsole.exe", "mintty.exe",
)


def default_console_parents() -> tuple[str, ...]:
    return () if os.getenv("AGENT_COALESCER_CONSOLA") == "0" else DEFAULT_PROCESS_CONSOLE_PARENTS


# El escenario de riesgo escribe el codigo de pais aca para simular una IP de
# salida en otro pais (VPN). Es una simulacion declarada: un agente productivo
# resolveria el pais desde su IP publica.
COUNTRY_OVERRIDE_FILE = DEMO_ROOT / "country_override.txt"

# Analogo al override de pais: permite simular estar fuera de la red
# corporativa durante la demo. Sin override, isLocalIP se calcula de verdad
# (ver detect_real_is_local_ip en collectors.py).
ISLOCALIP_OVERRIDE_FILE = DEMO_ROOT / "islocalip_override.txt"

# Debe ser menor que la pausa entre operaciones de scripts/demo_exfil.py: el
# sondeo no ve una operación que ocurra y se deshaga dentro del mismo ciclo.
DEFAULT_POLL_INTERVAL_SEC = 1.0
DEFAULT_DEBOUNCE_SEC = 2.0
# 180, no 40: el default viejo (40) causaba no-determinismo severo de nivel de
# riesgo entre corridas idénticas de demo_exfil.py (descartes de eventos
# dependientes del timing de cada corrida).
# 180 = 4.5x el viejo default, con margen sobre el volumen real observado en esos
# ensayos (demo_exfil.py se mantuvo <300/min, 0 descartes con tope en 300).
DEFAULT_MAX_EVENTS_PER_MINUTE = 180

# 3h: suficiente para cubrir una desconexion larga de demo sin, en la mayoria
# de los casos, cruzar una medianoche calendario y disparar los huecos de
# is_backdated conocidos en la API.
DEFAULT_BUFFER_TTL_HOURS = 3.0
# Orden de magnitud "decenas de miles" que el diagnostico de resiliencia
# estimo para una desconexion de horas al tope duro de DEFAULT_MAX_EVENTS_PER_MINUTE;
# cota superior para que una desconexion excepcionalmente larga no deje crecer
# el archivo de buffer sin limite.
DEFAULT_BUFFER_MAX_EVENTS = 20000

# RF 2.3, iteracion 2, prerequisito 2 (circuit breaker 401/403 vs 5xx):
# 3 consecutivos, mismo orden de magnitud que connect_retry_attempts=2 de
# ScoringClient. Cada 401/403 ya se resuelve en un solo intento (sin backoff
# intra-request como el 5xx), asi que 3 son 3 eventos/ciclos reales distintos
# - no abre por un unico fallo posiblemente transitorio (ej. carrera durante
# rotacion de key) sin tardar demasiado en reaccionar.
DEFAULT_BREAKER_THRESHOLD = 3
# 300s (5 min): con el TTL de 3h (10800s) del buffer, caben ~36 sondeos antes
# de que el evento mas viejo expire - margen real para detectar recuperacion
# dentro de esa ventana, cortando el trafico inutil de ~10800 intentos/3h
# (cadencia normal de 1s) a ~36 mientras la key siga revocada.
DEFAULT_BREAKER_POLL_INTERVAL_SEC = 300.0

# "marked": NetworkCollector solo mira conexiones de process_markers (default,
# comportamiento de siempre). "all": mira conexiones de cualquier proceso del
# usuario actual, sensor de red independiente de la señal de proceso.
NETWORK_SCOPE_MARKED = "marked"
NETWORK_SCOPE_ALL = "all"
DEFAULT_NETWORK_SCOPE = NETWORK_SCOPE_MARKED


def default_uid() -> str:
    return f"{platform.node()}-{getpass.getuser()}"


def default_agent_id() -> str:
    """Identidad del proceso agente, separada de `uid` (usuario vigilado).
    Misma convencion que `default_uid()` por ahora; funcion propia para que
    `--uid`/`--agent-id` puedan divergir sin acoplar ambos campos."""
    return f"{platform.node()}-{getpass.getuser()}"


def etiqueta_carpeta(watch_dir: Path) -> str:
    """Carpeta vigilada relativa a DEMO_ROOT: `carpeta` nunca lleva ruta absoluta del host (P-85).
    Config.validate() ya exige que este dentro de DEMO_ROOT."""
    return watch_dir.resolve().relative_to(DEMO_ROOT.resolve()).as_posix()


def default_watch_dirs() -> tuple[Path, ...]:
    """Carpetas vigiladas. `AGENT_WATCH_DIRS` (separadas por `os.pathsep`) permite
    sumar mas de una sin flags repetidos; sin la env var, el default sigue siendo
    la unica carpeta de demo de siempre."""
    raw = os.getenv("AGENT_WATCH_DIRS")
    if not raw:
        return (DEFAULT_WATCH_DIR,)
    return tuple(Path(part) for part in raw.split(os.pathsep) if part)


@dataclass(frozen=True)
class AgentConfig:
    uid: str = field(default_factory=default_uid)
    agent_id: str = field(default_factory=default_agent_id)
    country: str = DEFAULT_COUNTRY
    api_url: str = DEFAULT_API_URL
    # Sin fallback a SCORING_ADMIN_KEY: la key maestra solo entra con
    # allow_admin_key (--allow-admin-key) y la API en loopback, ver validate_api.
    api_key: str | None = field(default_factory=lambda: os.getenv(DEFAULT_API_KEY_ENV) or None)
    allow_admin_key: bool = False

    watch_dirs: tuple[Path, ...] = field(default_factory=default_watch_dirs)
    protected_path: Path = DEFAULT_PROTECTED_PATH
    acl_backup_path: Path = DEFAULT_ACL_BACKUP
    suspended_state_path: Path = DEFAULT_SUSPENDED_STATE
    event_buffer_path: Path = DEFAULT_EVENT_BUFFER_PATH
    process_markers: tuple[str, ...] = DEFAULT_PROCESS_MARKERS
    app_markers: tuple[str, ...] = DEFAULT_APP_MARKERS
    process_noise_denylist: tuple[str, ...] = DEFAULT_PROCESS_NOISE_DENYLIST
    process_coalesce_names: tuple[str, ...] = DEFAULT_PROCESS_COALESCE_LIST
    process_console_parents: tuple[str, ...] = field(default_factory=default_console_parents)
    country_override_file: Path = COUNTRY_OVERRIDE_FILE
    is_local_ip_override_file: Path = ISLOCALIP_OVERRIDE_FILE

    poll_interval_sec: float = DEFAULT_POLL_INTERVAL_SEC
    debounce_sec: float = DEFAULT_DEBOUNCE_SEC
    max_events_per_minute: int = DEFAULT_MAX_EVENTS_PER_MINUTE
    buffer_ttl_hours: float = DEFAULT_BUFFER_TTL_HOURS
    buffer_max_events: int = DEFAULT_BUFFER_MAX_EVENTS
    breaker_threshold: int = DEFAULT_BREAKER_THRESHOLD
    breaker_poll_interval_sec: float = DEFAULT_BREAKER_POLL_INTERVAL_SEC
    network_scope: str = DEFAULT_NETWORK_SCOPE
    dry_run_enforcement: bool = False
    # Hora local argentina con la que se sellan los eventos. None = hora real.
    hora_simulada: int | None = None
    # Si esta activo, crea watch_dir/protected_path cuando no existen en vez de
    # abortar. Solo aplica una vez que ambos ya pasaron el chequeo de blast
    # radius (deben resolver dentro de DEMO_ROOT), asi no se relaja esa guarda.
    auto_create_dirs: bool = field(
        default_factory=lambda: os.getenv("AGENT_AUTO_CREATE_DEMO_DIR") == "1"
    )

    def validate_scope(self) -> None:
        """Blast radius: unica validacion que necesita --revert. No chequea
        existencia ni crea carpetas."""
        resolved = self.protected_path.resolve()
        if DEMO_ROOT.resolve() not in (resolved, *resolved.parents):
            raise ValueError(
                f"protected_path debe estar dentro de {DEMO_ROOT}, recibido {resolved}"
            )

    def validate_api(self) -> None:
        """Canal y credencial: https fuera de loopback, y key de agente propia
        salvo demo local explicita (--allow-admin-key con la API en loopback)."""
        exigir_https_fuera_de_loopback(self.api_url)
        loopback = es_url_loopback(self.api_url)
        if self.allow_admin_key and not loopback:
            raise ValueError(
                "--allow-admin-key solo se acepta con la API en loopback "
                f"(127.0.0.1, ::1, localhost); api_url={self.api_url!r}"
            )
        if not self.api_key and not self.allow_admin_key:
            raise ValueError(
                f"Falta {DEFAULT_API_KEY_ENV}: darla de alta con "
                "'python scripts/manage_agent_key.py alta <agent_id> --uid <uid>' y "
                "definirla en el entorno (o --api-key). Solo para demo local: "
                "--allow-admin-key con la API en 127.0.0.1 usa SCORING_ADMIN_KEY."
            )

    def validate(self) -> None:
        if not self.uid:
            raise ValueError("uid vacio: el motor lo usa como clave de estado")
        if self.hora_simulada is not None and not 0 <= self.hora_simulada <= 23:
            raise ValueError(f"hora simulada fuera de rango 0..23: {self.hora_simulada}")
        if self.network_scope not in (NETWORK_SCOPE_MARKED, NETWORK_SCOPE_ALL):
            raise ValueError(
                f"network_scope invalido: {self.network_scope!r} "
                f"(valores validos: {NETWORK_SCOPE_MARKED!r}, {NETWORK_SCOPE_ALL!r})"
            )

        self.validate_scope()

        if not self.watch_dirs:
            raise ValueError("watch_dirs vacio: no hay ninguna carpeta para vigilar")

        demo_root_resuelto = DEMO_ROOT.resolve()
        for watch_dir in self.watch_dirs:
            resolved_watch = watch_dir.resolve()
            if demo_root_resuelto not in (resolved_watch, *resolved_watch.parents):
                raise ValueError(
                    f"watch_dir debe estar dentro de {DEMO_ROOT}, recibido {resolved_watch}"
                )

        if self.auto_create_dirs:
            for watch_dir in self.watch_dirs:
                watch_dir.mkdir(parents=True, exist_ok=True)
            self.protected_path.mkdir(parents=True, exist_ok=True)

        for watch_dir in self.watch_dirs:
            if not watch_dir.is_dir():
                raise ValueError(
                    f"La carpeta vigilada no existe: {watch_dir}. "
                    f"Crearla con 'mkdir \"{watch_dir}\"' o arrancar con "
                    f"AGENT_AUTO_CREATE_DEMO_DIR=1 para que se cree sola."
                )
        # Se verifica al arrancar y no al aplicar la accion: descubrir que la
        # carpeta no existe recien cuando el score cruza el umbral significa
        # descubrirlo en medio de la demostracion.
        if not self.protected_path.is_dir():
            raise ValueError(
                f"La carpeta protegida no existe: {self.protected_path}. "
                f"Crearla con 'mkdir \"{self.protected_path}\"' o arrancar con "
                f"AGENT_AUTO_CREATE_DEMO_DIR=1 para que se cree sola."
            )

        self.validate_api()
