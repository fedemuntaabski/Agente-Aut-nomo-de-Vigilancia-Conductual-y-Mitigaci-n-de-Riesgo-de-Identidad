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

Sin `accion_id` en la respuesta (o con uno desconocido) no se ejecuta nada
(fail-safe): no hay mapeo de respaldo por `nivel_sugerido`; la API siempre
devuelve la acción en `POST /eventos`.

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

La reversión restaura la ACL previa desde el backup que `/save` grabó antes de
denegar. `/save` guarda los nombres relativos al padre de la carpeta
(`confidencial`, `confidencial\\x.txt`), así que `/restore` recibe el padre:
    icacls "C:\\PFI_DEMO" /restore "C:\\PFI_DEMO\\acl_backup.txt" /C
Las denegaciones que el usuario ya tenía antes del agente vuelven tal cual.
Sólo si no hay backup o el `/restore` falla se usa el respaldo
`icacls <carpeta> /remove:d <usuario> /T /C`, que quita TODAS las denegaciones
de ese usuario en el árbol (también las previas al agente); el uso del respaldo
queda en el log y en `RevertOutcome.respaldo_remove_d`. El backup se borra sólo
tras un `/restore` exitoso, para que el próximo `deny_path` regrabe la línea de
base real; si el restore falla se conserva para reintentar o restaurar a mano.
Con `/C` icacls sigue ante errores por archivo y puede salir con 0: el resumen
de salida ("Failed processing N files" / "error al procesar N archivos") se
revisa y un N > 0 cuenta como fallo.
"""
from __future__ import annotations

import getpass
import json
import logging
import os
import re
import subprocess
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import psutil

from agent.process_filter import _normalized_account_name, matches_process_filter

logger = logging.getLogger("agent.enforcement")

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
    antes se perdia al devolver solo `list[str]` (RNF-06). `respaldo_remove_d`
    marca que la ACL no se restauro desde el backup sino con `/remove:d`;
    `detalle` dice por que (fallo o uso del respaldo)."""
    actions: list[str]
    ok: bool = True
    respaldo_remove_d: bool = False
    detalle: str = ""


def _current_principal() -> str:
    domain = os.environ.get("USERDOMAIN")
    user = getpass.getuser()
    return f"{domain}\\{user}" if domain else user


# Resumen final de icacls, texto de ICacls.exe.mui: en-US "Failed processing
# %2 files", es-ES "error al procesar %2 archivos". "no se pudieron procesar"
# no aparece en el MUI es-ES de Windows 10, se acepta por si otra build lo usa.
_FALLIDOS_RE = re.compile(r"(?:failed processing|error al procesar|no se pudieron procesar)\s+(\d+)",
                          re.IGNORECASE)


def _run_icacls(args: list[str]) -> int:
    """Corre icacls; un codigo != 0 levanta `CalledProcessError`. Devuelve la
    cantidad de archivos fallidos del resumen: con `/C` icacls sigue ante
    errores por archivo y puede salir con 0 igual."""
    proc = subprocess.run(["icacls", *args], check=True, capture_output=True, text=True,
                          timeout=_ICACLS_TIMEOUT_SEC)
    match = _FALLIDOS_RE.search(f"{proc.stdout or ''}\n{proc.stderr or ''}")
    return int(match.group(1)) if match else 0


# Denegacion total en la salida de icacls: "(N)" (sin acceso, la que aplica
# _deny_path con F) o "(DENY)" (denegacion parcial). No se traducen: en es-ES
# icacls tambien muestra "(N)".
_MARCAS_DENY = ("(n)", "(deny)")


def _deny_en_acl(path: Path, principal: str) -> bool:
    """¿La ACL de `path` tiene una denegacion para `principal`? Ante cualquier
    error de icacls responde False (el llamador vuelve a denegar, idempotente)."""
    try:
        proc = subprocess.run(["icacls", str(path)], capture_output=True, text=True,
                              timeout=_ICACLS_TIMEOUT_SEC)
    except (subprocess.SubprocessError, OSError) as exc:
        logger.debug("No se pudo leer la ACL de %s: %s", path, exc)
        return False
    if proc.returncode != 0 or not isinstance(proc.stdout, str):
        return False
    prefijo = f"{principal}:".casefold()
    for linea in proc.stdout.splitlines():
        ace = linea.replace(str(path), "", 1).strip().casefold()
        if ace.startswith(prefijo) and any(m in ace for m in _MARCAS_DENY):
            return True
    return False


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
        """Ejecuta la acción que indica `accion_id`. Sin `accion_id` no hace nada
        (fail-safe: `nivel` solo se loguea, no hay mapeo de respaldo)."""
        self.ultimos_fallos = []
        if accion_id is not None:
            return self._apply_accion(accion_id)
        if nivel is not None:
            logger.warning("accion_id ausente en la respuesta (nivel=%s); no se ejecuta nada", nivel)
        return []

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
        """Restaura la ACL previa desde el backup de `/save`; `/remove:d` solo
        como respaldo (sin backup o con el restore fallido). Ver docstring del
        modulo."""
        path = self._policy.protected_path
        backup = self._policy.acl_backup_path
        if not path.exists():
            return RevertOutcome(actions=[], ok=True)
        principal = _current_principal()
        if self._dry_run:
            metodo = f"/restore desde {backup.name}" if backup.exists() else "respaldo /remove:d"
            logger.info("[dry-run] restauraria el acceso a %s para %s (%s)", path, principal, metodo)
            self._path_denied = False
            return RevertOutcome(actions=[f"[dry-run] restaurar acceso en {path} ({metodo})"], ok=True)

        if not backup.exists():
            motivo = f"sin backup de ACL ({backup.name})"
        else:
            # /save guardo nombres relativos al padre: /restore recibe el padre.
            try:
                fallidos = _run_icacls([str(path.parent), "/restore", str(backup), "/C"])
            except (subprocess.CalledProcessError, subprocess.TimeoutExpired, OSError) as exc:
                motivo = f"fallo icacls /restore: {exc}"
            else:
                if not fallidos:
                    self._path_denied = False
                    logger.info("ACL de %s restaurada desde %s", path, backup)
                    acciones = [f"ACL restaurada desde {backup.name} en {path}"]
                    if self._descartar_backup_acl():
                        acciones.append(f"backup de ACL descartado ({backup.name})")
                    return RevertOutcome(actions=acciones, ok=True)
                motivo = f"icacls /restore no proceso {fallidos} archivo(s)"

        logger.warning("%s: se usa el respaldo /remove:d sobre %s, que quita TODAS las "
                       "denegaciones de %s en el arbol (tambien las previas al agente)",
                       motivo, path, principal)
        acciones = [f"respaldo /remove:d usado: {motivo}"]
        try:
            fallidos = _run_icacls([str(path), "/remove:d", principal, "/T", "/C"])
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired, OSError) as exc:
            logger.error("No se pudo revertir la denegacion sobre %s: %s", path, exc)
            return RevertOutcome(actions=acciones, ok=False, respaldo_remove_d=True,
                                 detalle=f"{motivo}; fallo icacls /remove:d: {exc}")
        if fallidos:
            logger.error("icacls /remove:d sobre %s no proceso %d archivo(s)", path, fallidos)
            return RevertOutcome(actions=acciones, ok=False, respaldo_remove_d=True,
                                 detalle=f"{motivo}; /remove:d: {fallidos} archivo(s) no procesados")
        self._path_denied = False
        logger.info("Acceso restaurado sobre %s para %s (respaldo /remove:d)", path, principal)
        acciones.append(f"acceso restaurado en {path} (respaldo /remove:d)")
        return RevertOutcome(actions=acciones, ok=True, respaldo_remove_d=True, detalle=motivo)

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
        # El listado funciono, pero eso no prueba que la denegacion se haya ido:
        # FindFirstFile abre la carpeta con intencion de backup, asi que un
        # proceso elevado con SeBackupPrivilege habilitado (el runner de CI)
        # lista igual. Se confirma en la ACL.
        if _deny_en_acl(self._policy.protected_path, _current_principal()):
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
                # Fallo, no accion: con esto la confirmacion sale 'parcial', no 'ejecutado'.
                self.ultimos_fallos.append(
                    f"suspendido(s) SIN registro recuperable ({detalle}): "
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
            fallidos = _run_icacls([str(self._policy.protected_path), "/save", str(backup), "/T", "/C"])
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired, OSError) as exc:
            logger.error("Fallo el backup de ACL en %s: %s", backup, exc)
            return False
        if fallidos:
            # Backup incompleto: se borra para que no se reutilice y no se
            # deniega sobre archivos que el /restore no podria devolver.
            logger.error("icacls /save no proceso %d archivo(s); backup %s descartado",
                         fallidos, backup)
            backup.unlink(missing_ok=True)
            return False
        logger.info("ACL previa guardada en %s", backup)
        return True

    def _descartar_backup_acl(self) -> bool:
        """Borra el backup tras un `/restore` exitoso.

        Con la ACL ya de vuelta en su línea de base, conservarlo dejaría el
        próximo `/restore` apuntando al estado de una demo anterior. Borrarlo
        obliga a `_backup_acl` a regrabar la línea de base real en la próxima
        denegación. Si el `/restore` falla (o se usa el respaldo `/remove:d`),
        `revert` no llega acá y el backup queda para reintentar o restaurar a
        mano."""
        backup = self._policy.acl_backup_path
        if not backup.exists():
            return False
        try:
            backup.unlink()
        except OSError as exc:
            logger.error("No se pudo borrar el backup de ACL %s: %s", backup, exc)
            return False
        return True
