"""Acciones de mitigación locales: el Policy Enforcement Point propiamente dicho.

Enforcement graduado, siguiendo el modelo RADAC (la autorización no es binaria).
La API decide la CLASE de acción a ejecutar vía `accion_id` en la respuesta de
`POST /eventos` (contrato documentado en `docs/agente/arquitectura_agent.md`,
espejo de `ACCION_ID` en `api/app/scoring/hybrid_service.py`):

    accion_id='alertar'             -> sin acción concreta (el log del veredicto ya alerta)
    accion_id='terminar_procesos'   -> termina los procesos marcados
    accion_id='denegar_carpeta'     -> deniega el acceso a la carpeta protegida
    accion_id='terminar_y_denegar'  -> ambas, acumulativo
    accion_id='suspender_proceso'   -> pausa (no termina) los procesos marcados, reversible
    accion_id='notificar_admin'     -> sin acción concreta (se resuelve del lado de la API)

Si la respuesta no trae `accion_id` (API vieja o degradada), se cae a un fallback
por `nivel_sugerido` que replica el mapeo de arriba (alto->terminar_procesos,
critico->terminar_y_denegar) usando `NIVEL_ORDEN` local. Desde RF-13 la API
soporta 3 a 6 niveles configurables con nombres arbitrarios (ver
`api/app/scoring/config_store.py`) — este fallback sigue asumiendo los 4
nombres fijos historicos, path de degradacion de baja prioridad que no se
generalizo: si `nivel_sugerido` no es uno de esos 4 nombres, `_alcanza`
devuelve `False` y no aplica ninguna accion (fail-safe), en vez de romper.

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
import json
import logging
import os
import subprocess
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import psutil

from agent.process_filter import _normalized_account_name, matches_process_filter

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
ACCION_SUSPENDER_PROCESO = "suspender_proceso"
ACCION_NOTIFICAR_ADMIN = "notificar_admin"

_ICACLS_TIMEOUT_SEC = 30


@dataclass(frozen=True)
class EnforcementPolicy:
    process_markers: tuple[str, ...]
    protected_path: Path
    acl_backup_path: Path
    suspended_state_path: Path


@dataclass
class RevertOutcome:
    """Resultado de `revert()`/`resume_suspended_processes()`: distingue "nada
    que hacer" (ok=True, actions=[]) de un fallo real (ok=False), algo que
    antes se perdia al devolver solo `list[str]` (RNF-06)."""
    actions: list[str]
    ok: bool = True


def _alcanza(nivel: str, nivel_minimo: str) -> bool:
    if nivel not in NIVEL_ORDEN:
        return False
    return NIVEL_ORDEN.index(nivel) >= NIVEL_ORDEN.index(nivel_minimo)


def _current_principal() -> str:
    domain = os.environ.get("USERDOMAIN")
    user = getpass.getuser()
    return f"{domain}\\{user}" if domain else user


def _run_icacls(args: list[str]) -> None:  # pragma: no cover - ejecuta icacls real sobre el SO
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
        # Fallos reales de la ultima `apply` (no incluye "ya estaba aplicado"):
        # lo usa agent/main.py para distinguir sin_cambios / fallido / parcial.
        self.ultimos_fallos: list[str] = []

    @property
    def dry_run(self) -> bool:
        return self._dry_run

    def apply(self, nivel: str | None, accion_id: str | None = None) -> list[str]:
        """Ejecuta la acción que indica `accion_id`. Sin `accion_id` (API vieja o
        degradada) cae a un fallback por `nivel_sugerido`. Sin ninguno de los dos,
        no hace nada (fail-safe: no hay veredicto que ejecutar)."""
        self.ultimos_fallos = []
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
        if accion_id == ACCION_SUSPENDER_PROCESO:
            return self._do_suspend()
        if accion_id == ACCION_NOTIFICAR_ADMIN:
            return []
        logger.warning("accion_id desconocida: %s, no se ejecuta nada", accion_id)
        return []

    def _do_terminate(self) -> list[str]:
        return self._terminate_marked_processes()

    def _do_suspend(self) -> list[str]:
        return self._suspend_marked_processes()

    def _do_deny(self) -> list[str]:
        if self._deny_vigente():
            return []
        if self._deny_abandonado:
            self.ultimos_fallos.append(f"no se pudo denegar {self._policy.protected_path} (desistido)")
            return []
        if self._deny_path():
            return [f"acceso denegado a {self._policy.protected_path}"]
        self.ultimos_fallos.append(f"no se pudo denegar {self._policy.protected_path}")
        # Un fallo de icacls se repetiria identico en cada evento: se reporta
        # una vez y se deja de intentar.
        self._deny_abandonado = True
        logger.error("Se desiste de denegar %s hasta reiniciar el agente",
                     self._policy.protected_path)
        return []

    def revert(self) -> RevertOutcome:
        if not self._policy.protected_path.exists():
            return RevertOutcome(actions=[], ok=True)
        principal = _current_principal()
        if self._dry_run:
            logger.info("[dry-run] restauraria el acceso a %s para %s",
                        self._policy.protected_path, principal)
            self._path_denied = False
            return RevertOutcome(
                actions=[f"[dry-run] restaurar acceso en {self._policy.protected_path}"],
                ok=True,
            )
        try:
            _run_icacls([str(self._policy.protected_path), "/remove:d", principal, "/T", "/C"])
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired, OSError) as exc:
            logger.error("No se pudo revertir la denegacion sobre %s: %s",
                         self._policy.protected_path, exc)
            return RevertOutcome(actions=[], ok=False)
        self._path_denied = False
        logger.info("Acceso restaurado sobre %s para %s", self._policy.protected_path, principal)
        acciones = [f"acceso restaurado en {self._policy.protected_path}"]
        if self._descartar_backup_acl():
            acciones.append(f"backup de ACL descartado ({self._policy.acl_backup_path.name})")
        return RevertOutcome(actions=acciones, ok=True)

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

    def _registrar_fallo_proceso(self, label: str | None, exc: Exception) -> None:
        """Un proceso que ya matcheo el filtro y no pudo tratarse es un fallo
        real. Sin `label` el error fue al leer/filtrar un proceso ajeno (no
        sabemos si era objetivo); `NoSuchProcess` = ya no existe, objetivo
        cumplido."""
        if label is not None and not isinstance(exc, psutil.NoSuchProcess):
            self.ultimos_fallos.append(f"{label}: {exc}")

    def _terminate_marked_processes(self) -> list[str]:
        own_pid = os.getpid()
        own_user = _normalized_account_name(getpass.getuser())
        terminated: list[str] = []

        # process_iter(attrs=[...]) hace el fetch de esos atributos (incluye
        # cmdline() via ReadProcessMemory en Windows) ANTES de yieldear cada
        # proceso, y solo atrapa NoSuchProcess internamente - un OSError
        # crudo (ej. WinError 87, proceso que cambia de estado a mitad de
        # lectura) escapaba del try/except de abajo porque ocurria en el
        # propio "for", no en el cuerpo del loop. Se itera sin attrs y se
        # leen los atributos a mano, ya protegidos.
        for proc in psutil.process_iter():
            label = None
            try:
                if not matches_process_filter(proc, own_pid, own_user, self._policy.process_markers):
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
                logger.warning("Proceso terminado por politica (no reversible): %s", label)
                terminated.append(f"proceso terminado {label} - no reversible")
            except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess, OSError) as exc:
                logger.warning("Proceso no accesible durante el barrido: %s", exc)
                self._registrar_fallo_proceso(label, exc)
            except psutil.Error as exc:
                logger.error("Fallo al terminar un proceso marcado: %s", exc)
                self._registrar_fallo_proceso(label, exc)

        return terminated

    def _suspend_marked_processes(self) -> list[str]:
        """Mismo filtro de PIDs que `_terminate_marked_processes` (propio PID
        excluido, mismo usuario, marcador en cmdline), pero pausa en vez de
        matar. Reversible via `resume_suspended_processes`, incluso desde una
        invocación nueva del agente (el estado se persiste en disco, no solo
        en memoria — un PID puede reasignarse entre medio)."""
        own_pid = os.getpid()
        own_user = _normalized_account_name(getpass.getuser())
        suspended: list[str] = []
        nuevas_entradas: list[dict] = []

        for proc in psutil.process_iter():
            label = None
            try:
                if not matches_process_filter(proc, own_pid, own_user, self._policy.process_markers):
                    continue

                label = f"{proc.name()} (pid={proc.pid})"
                if self._dry_run:
                    logger.info("[dry-run] suspenderia %s", label)
                    suspended.append(f"[dry-run] suspender {label}")
                    continue

                if proc.status() == psutil.STATUS_STOPPED:
                    continue  # ya suspendido, no duplicar la entrada de estado

                try:
                    exe = proc.exe()
                except (psutil.AccessDenied, OSError):
                    exe = proc.name()

                proc.suspend()
                logger.warning("Proceso suspendido por politica: %s", label)
                suspended.append(f"proceso suspendido {label}")
                nuevas_entradas.append({
                    "exe": exe,
                    "suspendido_en": datetime.now(timezone.utc).isoformat(),
                })
            except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess, OSError) as exc:
                logger.warning("Proceso no accesible durante el barrido: %s", exc)
                self._registrar_fallo_proceso(label, exc)
            except psutil.Error as exc:
                logger.error("Fallo al suspender un proceso marcado: %s", exc)
                self._registrar_fallo_proceso(label, exc)

        if nuevas_entradas:
            estado = self._load_suspended_state()
            estado.extend(nuevas_entradas)
            if not self._save_suspended_state(estado):
                detalle = ", ".join(e["exe"] for e in nuevas_entradas)
                suspended.append(
                    f"ADVERTENCIA: suspendido(s) SIN registro recuperable ({detalle}): "
                    "fallo al guardar estado, requiere intervencion manual"
                )

        return suspended

    def _load_suspended_state(self) -> list[dict]:
        path = self._policy.suspended_state_path
        if not path.exists():
            return []
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            logger.error("No se pudo leer el estado de procesos suspendidos %s: %s", path, exc)
            return []

    def _save_suspended_state(self, entradas: list[dict]) -> bool:
        path = self._policy.suspended_state_path
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(entradas), encoding="utf-8")
            return True
        except OSError as exc:
            logger.error("No se pudo guardar el estado de procesos suspendidos %s: %s", path, exc)
            return False

    def resume_suspended_processes(self) -> RevertOutcome:
        """Parte del flujo de `--revert`: reanuda, en una invocación NUEVA del
        agente, cualquier proceso vivo que siga suspendido y matchee lo
        registrado en `suspended_state_path`. No re-verifica el marcador de
        politica (limite aceptado, documentado — ver cierre de sesión): matchea
        por ejecutable + estado STOPPED, que alcanza para el alcance del PFI."""
        entradas = self._load_suspended_state()
        if not entradas:
            return RevertOutcome(actions=[], ok=True)

        pendientes: list[dict] = []
        acciones: list[str] = []
        ok = True
        for entrada in entradas:
            exe = entrada.get("exe")
            resumido = False
            for proc in psutil.process_iter():
                try:
                    if proc.status() != psutil.STATUS_STOPPED:
                        continue
                    try:
                        proc_exe = proc.exe()
                    except (psutil.AccessDenied, OSError):
                        proc_exe = proc.name()
                    if proc_exe != exe:
                        continue

                    label = f"{proc.name()} (pid={proc.pid})"
                    if self._dry_run:
                        logger.info("[dry-run] reanudaria %s", label)
                        acciones.append(f"[dry-run] reanudar {label}")
                    else:
                        proc.resume()
                        logger.info("Proceso reanudado: %s", label)
                        acciones.append(f"proceso reanudado {label}")
                    resumido = True
                    break
                except psutil.NoSuchProcess:
                    continue
                except psutil.Error as exc:
                    logger.error("Fallo al reanudar un proceso suspendido: %s", exc)
                    ok = False

            if not resumido:
                pendientes.append(entrada)

        if not self._dry_run:
            if not self._save_suspended_state(pendientes):
                ok = False
        return RevertOutcome(actions=acciones, ok=ok)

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
