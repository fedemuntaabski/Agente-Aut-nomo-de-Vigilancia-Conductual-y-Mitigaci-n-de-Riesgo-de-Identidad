"""Acciones de mitigación locales: el Policy Enforcement Point propiamente dicho.

Enforcement graduado, siguiendo el modelo RADAC (la autorización no es binaria).
La API decide la CLASE de acción a ejecutar vía `accion_id` en la respuesta de
`POST /eventos` (contrato documentado en `docs/agente/arquitectura_agent.md`,
espejo de `ACCION_ID` en `api/app/scoring/hybrid_service.py`):

    accion_id='alertar'             -> sin acción concreta (el log del veredicto ya alerta)
    accion_id='terminar_procesos'   -> termina los procesos marcados
    accion_id='denegar_carpeta'     -> deniega el acceso a la carpeta protegida
    accion_id='terminar_y_denegar'  -> ambas, acumulativo

Si la respuesta no trae `accion_id` (API vieja o degradada), se cae a un fallback
por `nivel_sugerido` que replica el mapeo de arriba (alto->terminar_procesos,
critico->terminar_y_denegar) usando `NIVEL_ORDEN` local.

RESTRICCIONES DE SEGURIDAD (son parte del diseño, no recomendaciones):

1. La API nunca indica QUÉ proceso terminar ni QUÉ carpeta denegar más allá de
   la ya configurada: sólo indica la CLASE de acción (`accion_id`). El objetivo
   concreto lo elige siempre el agente desde su allowlist/policy local. El canal
   es HTTP plano sin firma de respuesta, así que sin esta separación quien
   suplantara a la API obtendría ejecución de acciones arbitrarias en el endpoint.
2. El match de procesos es por marcador en la línea de comandos, nunca por
   nombre de intérprete: una allowlist con 'python.exe' terminaría el propio
   agente. Además se excluye el PID propio y los procesos de otros usuarios.
3. `deny_path` sólo actúa sobre rutas dentro de `config.DEMO_ROOT` (validado en
   `AgentConfig.validate`) y sólo después de guardar el ACL previo. Si el backup
   falla, no se aplica la denegación.

La reversión se hace con `/remove:d`, que quita exactamente la entrada de
denegación agregada, en vez de reescribir la ACL completa. Si hiciera falta una
restauración total, el backup permite:
    icacls "C:\\PFI_DEMO" /restore "C:\\PFI_DEMO\\acl_backup.txt"
Ese backup sólo sobrevive mientras siga siendo útil: una reversión exitosa lo
descarta, para que el próximo `deny_path` regrabe la línea de base real y el
fallback nunca restaure el ACL de una corrida anterior.
"""
from __future__ import annotations

import getpass
import logging
import os
import subprocess
from dataclasses import dataclass
from pathlib import Path

import psutil

logger = logging.getLogger("agent.enforcement")

NIVEL_ORDEN = ["bajo", "medio", "alto", "critico"]
NIVEL_TERMINAR_PROCESO = "alto"
NIVEL_DENEGAR_CARPETA = "critico"

# Valores canonicos de `accion_id` (espejo de ACCION_ID en
# api/app/scoring/hybrid_service.py). Cualquier otro string es fail-safe: no
# ejecuta nada.
ACCION_ALERTAR = "alertar"
ACCION_TERMINAR_PROCESOS = "terminar_procesos"
ACCION_DENEGAR_CARPETA = "denegar_carpeta"
ACCION_TERMINAR_Y_DENEGAR = "terminar_y_denegar"

_ICACLS_TIMEOUT_SEC = 30


@dataclass(frozen=True)
class EnforcementPolicy:
    process_markers: tuple[str, ...]
    protected_path: Path
    acl_backup_path: Path


def _alcanza(nivel: str, nivel_minimo: str) -> bool:
    if nivel not in NIVEL_ORDEN:
        return False
    return NIVEL_ORDEN.index(nivel) >= NIVEL_ORDEN.index(nivel_minimo)


def _current_principal() -> str:
    domain = os.environ.get("USERDOMAIN")
    user = getpass.getuser()
    return f"{domain}\\{user}" if domain else user


def _run_icacls(args: list[str]) -> None:
    subprocess.run(["icacls", *args], check=True, capture_output=True, text=True,
                   timeout=_ICACLS_TIMEOUT_SEC)


class Enforcer:
    """Aplica y revierte las acciones locales. Idempotente: no reaplica la
    denegación de carpeta mientras siga vigente en la máquina."""

    def __init__(self, policy: EnforcementPolicy, dry_run: bool = False) -> None:
        self._policy = policy
        self._dry_run = dry_run
        self._path_denied = False
        self._deny_abandonado = False

    @property
    def dry_run(self) -> bool:
        return self._dry_run

    def apply(self, nivel: str | None, accion_id: str | None = None) -> list[str]:
        """Ejecuta la acción que indica `accion_id`. Sin `accion_id` (API vieja o
        degradada) cae a un fallback por `nivel_sugerido`. Sin ninguno de los dos,
        no hace nada (fail-safe: no hay veredicto que ejecutar)."""
        if accion_id is not None:
            return self._apply_accion(accion_id)
        if nivel is not None:
            logger.warning("accion_id ausente en la respuesta; fallback por nivel (%s)", nivel)
            return self._apply_nivel(nivel)
        return []

    def _apply_nivel(self, nivel: str) -> list[str]:
        applied: list[str] = []
        if _alcanza(nivel, NIVEL_TERMINAR_PROCESO):
            applied += self._do_terminate()
        if _alcanza(nivel, NIVEL_DENEGAR_CARPETA):
            applied += self._do_deny()
        return applied

    def _apply_accion(self, accion_id: str) -> list[str]:
        if accion_id == ACCION_ALERTAR:
            return []
        if accion_id == ACCION_TERMINAR_PROCESOS:
            return self._do_terminate()
        if accion_id == ACCION_DENEGAR_CARPETA:
            return self._do_deny()
        if accion_id == ACCION_TERMINAR_Y_DENEGAR:
            return self._do_terminate() + self._do_deny()
        logger.warning("accion_id desconocida: %s, no se ejecuta nada", accion_id)
        return []

    def _do_terminate(self) -> list[str]:
        return self._terminate_marked_processes()

    def _do_deny(self) -> list[str]:
        if self._deny_vigente() or self._deny_abandonado:
            return []
        if self._deny_path():
            return [f"acceso denegado a {self._policy.protected_path}"]
        # Un fallo de icacls se repetiria identico en cada evento: se reporta
        # una vez y se deja de intentar.
        self._deny_abandonado = True
        logger.error("Se desiste de denegar %s hasta reiniciar el agente",
                     self._policy.protected_path)
        return []

    def revert(self) -> list[str]:
        if not self._policy.protected_path.exists():
            return []
        principal = _current_principal()
        if self._dry_run:
            logger.info("[dry-run] restauraria el acceso a %s para %s",
                        self._policy.protected_path, principal)
            self._path_denied = False
            return [f"[dry-run] restaurar acceso en {self._policy.protected_path}"]
        try:
            _run_icacls([str(self._policy.protected_path), "/remove:d", principal, "/T", "/C"])
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired, OSError) as exc:
            logger.error("No se pudo revertir la denegacion sobre %s: %s",
                         self._policy.protected_path, exc)
            return []
        self._path_denied = False
        logger.info("Acceso restaurado sobre %s para %s", self._policy.protected_path, principal)
        acciones = [f"acceso restaurado en {self._policy.protected_path}"]
        if self._descartar_backup_acl():
            acciones.append(f"backup de ACL descartado ({self._policy.acl_backup_path.name})")
        return acciones

    def _deny_vigente(self) -> bool:
        """¿La denegación sigue aplicada en la máquina?

        No alcanza con recordarlo en memoria: `--revert` corre en OTRO proceso,
        así que tras revertir y repetir la demo el agente debe poder volver a
        denegar sin reiniciarse. En dry-run no hay nada que consultar."""
        if not self._path_denied:
            return False
        if self._dry_run:
            return True
        try:
            with os.scandir(self._policy.protected_path) as entries:
                next(entries, None)
        except PermissionError:
            return True
        except OSError as exc:
            logger.debug("No se pudo verificar la denegacion sobre %s: %s",
                         self._policy.protected_path, exc)
            return True
        self._path_denied = False
        return False

    def _terminate_marked_processes(self) -> list[str]:
        own_pid = os.getpid()
        own_user = getpass.getuser().lower()
        terminated: list[str] = []

        # process_iter(attrs=[...]) hace el fetch de esos atributos (incluye
        # cmdline() via ReadProcessMemory en Windows) ANTES de yieldear cada
        # proceso, y solo atrapa NoSuchProcess internamente - un OSError
        # crudo (ej. WinError 87, proceso que cambia de estado a mitad de
        # lectura) escapaba del try/except de abajo porque ocurria en el
        # propio "for", no en el cuerpo del loop. Se itera sin attrs y se
        # leen los atributos a mano, ya protegidos.
        for proc in psutil.process_iter():
            try:
                if proc.pid == own_pid:
                    continue
                username = (proc.username() or "").lower()
                if own_user not in username:
                    continue
                cmdline = " ".join(proc.cmdline() or [])
                if not any(marker in cmdline for marker in self._policy.process_markers):
                    continue

                label = f"{proc.name()} (pid={proc.pid})"
                if self._dry_run:
                    logger.info("[dry-run] terminaria %s", label)
                    terminated.append(f"[dry-run] terminar {label}")
                    continue

                proc.terminate()
                try:
                    proc.wait(timeout=3)
                except psutil.TimeoutExpired:
                    proc.kill()
                logger.warning("Proceso terminado por politica: %s", label)
                terminated.append(f"proceso terminado {label}")
            except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess, OSError) as exc:
                logger.debug("Proceso no accesible durante el barrido: %s", exc)
            except psutil.Error as exc:
                logger.error("Fallo al terminar un proceso marcado: %s", exc)

        return terminated

    def _deny_path(self) -> bool:
        path = self._policy.protected_path
        if not path.exists():
            logger.error("La carpeta protegida no existe: %s", path)
            return False

        principal = _current_principal()
        if self._dry_run:
            logger.info("[dry-run] denegaria %s a %s", path, principal)
            self._path_denied = True
            return True

        if not self._backup_acl():
            logger.error("Sin backup de ACL no se aplica la denegacion sobre %s", path)
            return False

        try:
            _run_icacls([str(path), "/deny", f"{principal}:(OI)(CI)F", "/T", "/C"])
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired, OSError) as exc:
            logger.error("Fallo icacls /deny sobre %s: %s", path, exc)
            return False

        self._path_denied = True
        logger.warning("Acceso denegado a %s para %s", path, principal)
        return True

    def _backup_acl(self) -> bool:
        backup = self._policy.acl_backup_path
        if backup.exists():
            return True
        try:
            backup.parent.mkdir(parents=True, exist_ok=True)
            _run_icacls([str(self._policy.protected_path), "/save", str(backup), "/T", "/C"])
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired, OSError) as exc:
            logger.error("Fallo el backup de ACL en %s: %s", backup, exc)
            return False
        logger.info("ACL previa guardada en %s", backup)
        return True

    def _descartar_backup_acl(self) -> bool:
        """Borra el backup tras una reversión exitosa.

        Con la ACL ya de vuelta en su línea de base, el backup no representa
        nada nuevo: conservarlo deja el fallback `icacls /restore` apuntando al
        estado de una demo anterior. Borrarlo obliga a `_backup_acl` a regrabar
        la línea de base real en la próxima denegación. Si la reversión falla,
        `revert` sale antes de llegar acá y el backup queda intacto para ese
        fallback manual."""
        backup = self._policy.acl_backup_path
        if not backup.exists():
            return False
        try:
            backup.unlink()
        except OSError as exc:
            logger.error("No se pudo borrar el backup de ACL %s: %s", backup, exc)
            return False
        return True
