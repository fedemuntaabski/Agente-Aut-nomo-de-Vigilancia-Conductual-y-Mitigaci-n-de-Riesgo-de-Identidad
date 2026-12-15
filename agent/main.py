"""Agente local (Policy Enforcement Point) del PFI.

Cierra el ciclo PDP->PEP: recolecta señales de la máquina, las envía a la API de
scoring (Policy Decision Point) y ejecuta acciones de mitigación reales sobre el
endpoint cuando el nivel de riesgo devuelto lo justifica.

El disparo se decide por `accion_id` (sin él no se ejecuta nada), no por un score numérico: así, bajar los umbrales desde
el dashboard (PUT /config/umbrales) cambia el comportamiento del agente en
caliente, sin tocar código.

Uso (requiere SCORING_AGENT_KEY; fuera de loopback, solo https://):
    python -m agent.main --uid demo-pfi --country AR
    python -m agent.main --uid demo-pfi --allow-admin-key  # demo local, API en 127.0.0.1
    python -m agent.main --uid demo-pfi --hora-simulada 11   # demo con hora declarada
    python -m agent.main --dry-run-enforcement      # ensayo, no toca la maquina
    python -m agent.main --revert                   # restaura la ACL y sale

Resiliencia (ya implementada): reintentos con backoff (agent/api_client.py),
buffer persistente JSONL (agent/event_buffer.py), circuit breaker 401/403 y
key individual por agente (tier agente, scripts/manage_agent_key.py).

FUERA DE ALCANCE (prueba de concepto, extensiones futuras):
  - persistencia como servicio de Windows (hay tarea programada via
    scripts/install_agent_task.ps1, no un servicio)
  - TLS mutuo, firma de la respuesta del PDP
  - catálogo completo de acciones (step-up auth, aislamiento de red, revocación
    de sesión)
  - hardening anti-tamper: el usuario puede terminar el agente
  - multiplataforma: sólo Windows
"""
from __future__ import annotations

import argparse
import logging
import os
import sys
import time
from datetime import datetime, timezone
from logging.handlers import RotatingFileHandler
from pathlib import Path

import psutil
import requests

from agent import collectors
from agent.api_client import ScoringClient, es_error_auth, es_rechazo_definitivo
from agent.collectors import (
    AppAccessCollector,
    Debouncer,
    EventFactory,
    FileSystemCollector,
    NetworkCollector,
    ProcessCollector,
    Signal,
)
from agent.config import DEMO_ROOT, AgentConfig, etiqueta_carpeta
from agent.enforcement import (
    ACCION_DENEGAR_CARPETA,
    ACCION_SUSPENDER_PROCESO,
    ACCION_TERMINAR_PROCESOS,
    ACCION_TERMINAR_Y_DENEGAR,
    Enforcer,
    EnforcementPolicy,
)
from agent.event_buffer import append_event, flush_pending

# RF-11: acciones que implican ejecución concreta sobre el host y por lo
# tanto ameritan confirmación a la API. 'alertar' y 'notificar_admin' no
# ejecutan nada localmente que confirmar (notificar_admin se resuelve entero
# del lado de la API, ver api/app/scoring/notifications.py).
ACCIONES_CONFIRMABLES = (
    ACCION_TERMINAR_PROCESOS,
    ACCION_DENEGAR_CARPETA,
    ACCION_TERMINAR_Y_DENEGAR,
    ACCION_SUSPENDER_PROCESO,
)

logger = logging.getLogger("agent")


def build_parser() -> argparse.ArgumentParser:
    defaults = AgentConfig()
    p = argparse.ArgumentParser(description="Agente PEP local del PFI.")
    p.add_argument("--uid", default=defaults.uid,
                   help="identidad vigilada (clave de estado del motor)")
    p.add_argument("--agent-id", default=defaults.agent_id,
                   help="identidad del proceso agente (separada de --uid)")
    p.add_argument("--country", default=defaults.country,
                   help="codigo de pais declarado por el agente")
    p.add_argument("--api-url", default=defaults.api_url, help="base URL de la API de scoring")
    p.add_argument("--api-key", default=defaults.api_key,
                   help="key de agente para X-API-Key (default: env SCORING_AGENT_KEY)")
    p.add_argument("--allow-admin-key", action="store_true",
                   help="solo demo local: sin key de agente, usa SCORING_ADMIN_KEY. "
                        "Se rechaza si --api-url no es loopback")
    p.add_argument("--watch-dir", type=Path, action="append", default=None,
                   help="carpeta vigilada (repetible; default: AGENT_WATCH_DIRS separada "
                        f"por '{os.pathsep}' o {defaults.watch_dirs[0]})")
    p.add_argument("--protected-path", type=Path, default=defaults.protected_path,
                   help="carpeta sobre la que se aplica la denegacion de acceso")
    p.add_argument("--process-marker", action="append", default=None,
                   help="marcador de linea de comandos para identificar procesos vigilados "
                        f"(repetible; default: {', '.join(defaults.process_markers)})")
    p.add_argument("--app-marker", action="append", default=None,
                   help="nombre de ejecutable vigilado como app de exfiltracion "
                        f"(repetible; default: {', '.join(defaults.app_markers)})")
    p.add_argument("--network-scope", choices=["marked", "all"], default=defaults.network_scope,
                   help="'marked': red solo de procesos marcados (default). "
                        "'all': red de todos los procesos del usuario actual")
    p.add_argument("--max-events-per-minute", type=int, default=defaults.max_events_per_minute,
                   help=f"tope global de eventos/minuto del debouncer (default: {defaults.max_events_per_minute})")
    p.add_argument("--poll-interval", type=float, default=defaults.poll_interval_sec,
                   help="segundos entre sondeos de procesos")
    p.add_argument("--breaker-threshold", type=int, default=defaults.breaker_threshold,
                   help="401/403 consecutivos para abrir el circuit breaker "
                        f"(default: {defaults.breaker_threshold})")
    p.add_argument("--breaker-poll-interval", type=float, default=defaults.breaker_poll_interval_sec,
                   help="segundos entre sondeos de flush_pending con el breaker abierto "
                        f"(default: {defaults.breaker_poll_interval_sec})")
    p.add_argument("--hora-simulada", type=int, default=defaults.hora_simulada,
                   help="hora local argentina con la que se sellan los eventos "
                        "(default: hora real de la maquina)")
    p.add_argument("--dry-run-enforcement", action="store_true",
                   help="loguea las acciones sin ejecutarlas")
    p.add_argument("--revert", action="store_true",
                   help="restaura el acceso a la carpeta protegida y termina")
    p.add_argument("--log-file", type=Path, default=os.getenv("AGENT_LOG_FILE"),
                   help="ademas de stdout, loguea a este archivo con rotacion "
                        "(default: env AGENT_LOG_FILE, sin archivo si no se setea)")
    return p


def config_from_args(args: argparse.Namespace) -> AgentConfig:
    defaults = AgentConfig()
    return AgentConfig(
        uid=args.uid,
        agent_id=args.agent_id,
        country=args.country,
        api_url=args.api_url,
        api_key=args.api_key or (os.getenv("SCORING_ADMIN_KEY") if args.allow_admin_key else None),
        allow_admin_key=args.allow_admin_key,
        watch_dirs=tuple(args.watch_dir) if args.watch_dir else defaults.watch_dirs,
        protected_path=args.protected_path,
        process_markers=tuple(args.process_marker) if args.process_marker else defaults.process_markers,
        app_markers=tuple(args.app_marker) if args.app_marker else defaults.app_markers,
        network_scope=args.network_scope,
        max_events_per_minute=args.max_events_per_minute,
        poll_interval_sec=args.poll_interval,
        breaker_threshold=args.breaker_threshold,
        breaker_poll_interval_sec=args.breaker_poll_interval,
        dry_run_enforcement=args.dry_run_enforcement,
        hora_simulada=args.hora_simulada,
    )


def build_enforcer(cfg: AgentConfig) -> Enforcer:
    policy = EnforcementPolicy(
        process_markers=cfg.process_markers,
        protected_path=cfg.protected_path,
        acl_backup_path=cfg.acl_backup_path,
        suspended_state_path=cfg.suspended_state_path,
    )
    return Enforcer(policy, dry_run=cfg.dry_run_enforcement)


def _estado_confirmacion(actions: list[str], fallos: list[str]) -> str:
    """RF-10: 'ejecutado' (hubo acciones, sin fallos), 'sin_cambios' (nada que
    hacer, ej. denegacion ya vigente), 'fallido' (error real, nada se aplico) o
    'parcial' (algo se aplico y algo fallo, ej. terminar_y_denegar)."""
    if fallos:
        return "parcial" if actions else "fallido"
    return "ejecutado" if actions else "sin_cambios"


def _confirmar_accion(client: ScoringClient, uid: str, accion_id: str,
                      actions: list[str], fallos: list[str]) -> None:
    """RF-11: confirma a la API la ejecución real de `accion_id`. Nunca se
    llama en dry-run (ahí no hubo ejecución real que confirmar)."""
    estado = _estado_confirmacion(actions, fallos)
    detalle = actions + [f"FALLO: {f}" for f in fallos]
    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    try:
        client.confirmar_accion(uid, accion_id, estado, detalle, timestamp)
    except requests.RequestException as exc:
        if es_error_auth(exc):
            logger.error(
                "No se pudo confirmar accion_id=%s: credencial revocada o invalida "
                "(breaker_open=%s), no un problema de red: %s",
                accion_id, client.breaker_open, exc,
            )
        else:
            logger.error("No se pudo confirmar accion_id=%s a la API: %s", accion_id, exc)


def handle_signal(signal: Signal, factory: EventFactory, client: ScoringClient,
                  enforcer: Enforcer, cfg: AgentConfig) -> None:
    """Envía una señal al PDP y aplica el veredicto localmente. Si el envío
    agota los reintentos de transporte, el evento se bufferiza en disco en
    vez de descartarse (ver agent/event_buffer.py). Un 4xx definitivo
    (400/413/422...) se descarta con log: reenviarlo daria el mismo rechazo
    y bloquearia el flush del buffer."""
    event = factory.build(signal)
    if client.breaker_open:
        # E75 C4: key muerta, sin HTTP; lo reenvia el sondeo del breaker (flush_pending).
        logger.debug("Breaker abierto: evento %s directo al buffer", signal.event_type)
        append_event(cfg.event_buffer_path, event, cfg.buffer_max_events)
        return
    try:
        verdict = client.post_event(event)
    except requests.RequestException as exc:
        if es_rechazo_definitivo(exc):
            logger.warning(
                "Evento descartado, la API lo rechazo de forma definitiva: uid=%s tipo=%s time=%s status=%s: %s",
                event.get("uid"), event.get("type"), event.get("time"), exc.response.status_code, exc,
            )
            return
        if es_error_auth(exc):
            logger.error(
                "No se pudo enviar el evento %s: credencial revocada o invalida "
                "(breaker_open=%s), no un problema de red: %s",
                signal.event_type, client.breaker_open, exc,
            )
        else:
            logger.error("No se pudo enviar el evento %s: %s", signal.event_type, exc)
        append_event(cfg.event_buffer_path, event, cfg.buffer_max_events)
        return

    nivel = verdict.get("nivel_sugerido")
    accion_id = verdict.get("accion_id")
    if nivel is not None and not isinstance(nivel, str):
        logger.warning("Respuesta de la API con tipo inesperado para nivel_sugerido: %r", nivel)
        nivel = None
    if accion_id is not None and not isinstance(accion_id, str):
        logger.warning("Respuesta de la API con tipo inesperado para accion_id: %r", accion_id)
        accion_id = None
    logger.info("%s -> score=%s nivel=%s cobertura=%s accion_id=%s isLocalIP=%s",
                signal.event_type, verdict.get("risk_score_hibrido"), nivel,
                verdict.get("cobertura"), accion_id, event.get("isLocalIP"))

    if accion_id is None:
        return
    actions = enforcer.apply(nivel, accion_id)
    for action in actions:
        logger.warning("ENFORCEMENT (%s): %s", accion_id or nivel, action)

    if not enforcer.dry_run and accion_id in ACCIONES_CONFIRMABLES:
        _confirmar_accion(client, event["uid"], accion_id, actions, enforcer.ultimos_fallos)


def run(cfg: AgentConfig) -> int:
    cfg.validate()
    fs_sources = tuple(FileSystemCollector(watch_dir, etiqueta_carpeta(watch_dir)) for watch_dir in cfg.watch_dirs)
    # P1: un unico snapshot de psutil.process_iter() por ciclo, compartido
    # entre los 3 colectores basados en procesos (antes cada uno barria la
    # tabla completa de procesos por su cuenta - 3x el costo por ciclo).
    procesos_iniciales = list(psutil.process_iter())
    proc_collectors = (
        # coalesce_names es exclusivo de ProcessCollector: AppAccessCollector
        # vigila herramientas de exfiltracion (7z/dropbox/filezilla) y ahi la
        # fidelidad per-PID se preserva entera.
        ProcessCollector(cfg.process_noise_denylist, procesos_iniciales,
                         coalesce_names=cfg.process_coalesce_names,
                         console_parents=cfg.process_console_parents),
        AppAccessCollector(cfg.app_markers, procesos_iniciales),
        NetworkCollector(cfg.process_markers, procesos_iniciales, scope=cfg.network_scope, raiz=DEMO_ROOT),
    )
    debouncer = Debouncer(cfg.debounce_sec, cfg.max_events_per_minute)
    factory = EventFactory(cfg.uid, cfg.agent_id,
                           collectors.country_provider(cfg.country, cfg.country_override_file),
                           collectors.time_provider(cfg.hora_simulada),
                           collectors.is_local_ip_provider(cfg.is_local_ip_override_file))
    enforcer = build_enforcer(cfg)

    logger.info("Agente PEP activo. uid=%s agent_id=%s api=%s vigilando=%s dry_run=%s",
                cfg.uid, cfg.agent_id, cfg.api_url, cfg.watch_dirs, cfg.dry_run_enforcement)
    if cfg.hora_simulada is not None:
        logger.warning("Timestamps SIMULADOS: los eventos se sellan a las %02d:00 hora "
                       "argentina, no con la hora real de la maquina", cfg.hora_simulada)

    with ScoringClient(cfg.api_url, cfg.api_key, breaker_threshold=cfg.breaker_threshold) as client:
        last_flush_attempt = 0.0
        try:
            flush_pending(cfg.event_buffer_path, client, cfg.buffer_ttl_hours)
            handle_signal(Signal(collectors.SESSION_STARTED, {}, "session:start"),
                          factory, client, enforcer, cfg)
            while True:
                # RF 2.3 iteracion 2, prerequisito 2: con el breaker abierto
                # (key revocada), flush_pending deja de correr cada ciclo
                # (~1s) y pasa a sondeo de baja frecuencia - reintentar cada
                # segundo contra una key muerta no tiene sentido. El buffer
                # sigue intacto con su TTL de siempre, sin descartarse.
                now = time.time()
                if not client.breaker_open or (now - last_flush_attempt) >= cfg.breaker_poll_interval_sec:
                    flush_pending(cfg.event_buffer_path, client, cfg.buffer_ttl_hours)
                    last_flush_attempt = now
                for source in fs_sources:
                    for signal in source.poll():
                        if debouncer.allow(signal):
                            handle_signal(signal, factory, client, enforcer, cfg)
                procesos = list(psutil.process_iter())
                for collector in proc_collectors:
                    for signal in collector.poll(procesos):
                        if debouncer.allow(signal):
                            handle_signal(signal, factory, client, enforcer, cfg)
                time.sleep(cfg.poll_interval_sec)
        except KeyboardInterrupt:
            logger.info("Detencion solicitada")
            handle_signal(Signal(collectors.SESSION_ENDED, {}, "session:end"),
                          factory, client, enforcer, cfg)
    return 0


def _configure_logging(log_file: Path | None) -> None:
    """Stdout siempre; suma un archivo rotado si se pide (5 x 1 MB). No
    reemplaza el stream a stdout, solo agrega un segundo handler."""
    fmt = "%(asctime)s - %(levelname)s - %(message)s"
    handlers: list[logging.Handler] = [logging.StreamHandler()]
    if log_file is not None:
        handlers.append(RotatingFileHandler(log_file, maxBytes=1_000_000,
                                            backupCount=5, encoding="utf-8"))
    logging.basicConfig(level=logging.INFO, format=fmt, handlers=handlers)


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    _configure_logging(args.log_file)
    cfg = config_from_args(args)

    if args.revert:
        try:
            cfg.validate_scope()
        except ValueError as exc:
            logger.error("Configuracion invalida: %s", exc)
            return 1
        enforcer = build_enforcer(cfg)
        revert_outcome = enforcer.revert()
        resume_outcome = enforcer.resume_suspended_processes()
        actions = revert_outcome.actions + resume_outcome.actions
        # HU-04 c3: --revert corre en otro proceso y el agente no persiste que
        # proceso termino, asi que el aviso es generico (sin nombre/pid).
        actions.append("aviso: los procesos terminados por 'terminar_procesos' no son "
                       "reversibles; relanzarlos a mano si hace falta")
        ok = revert_outcome.ok and resume_outcome.ok
        try:
            cfg.country_override_file.unlink(missing_ok=True)
            actions.append(f"pais simulado limpiado ({cfg.country_override_file.name})")
            cfg.is_local_ip_override_file.unlink(missing_ok=True)
            actions.append(f"isLocalIP simulado limpiado ({cfg.is_local_ip_override_file.name})")
        except OSError as exc:
            logger.error("No se pudo limpiar los archivos de override de demo: %s", exc)
            ok = False
        for action in actions:
            logger.info("%s", action)
        return 0 if ok else 1

    try:
        return run(cfg)
    except ValueError as exc:
        logger.error("Configuracion invalida: %s", exc)
        return 1


if __name__ == "__main__":
    sys.exit(main())
