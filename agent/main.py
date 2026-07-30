"""Agente local (Policy Enforcement Point) del PFI.

Cierra el ciclo PDP->PEP: recolecta señales de la máquina, las envía a la API de
scoring (Policy Decision Point) y ejecuta acciones de mitigación reales sobre el
endpoint cuando el nivel de riesgo devuelto lo justifica.

El disparo se decide por `nivel_sugerido`, no por un score numérico: así, bajar
los umbrales desde el dashboard (PUT /config/umbrales) cambia el comportamiento
del agente en caliente, sin tocar código.

Uso:
    python -m agent.main --uid demo-pfi --country AR
    python -m agent.main --uid demo-pfi --hora-simulada 11   # demo con hora declarada
    python -m agent.main --dry-run-enforcement      # ensayo, no toca la maquina
    python -m agent.main --revert                   # restaura la ACL y sale

FUERA DE ALCANCE (prueba de concepto, extensiones futuras):
  - persistencia como servicio de Windows / arranque automático
  - cola persistente, reintentos con backoff, resiliencia a caídas de la API
  - TLS mutuo, firma de la respuesta del PDP, tier de API key propio del agente
  - catálogo completo de acciones (step-up auth, aislamiento de red, revocación
    de sesión)
  - hardening anti-tamper: el usuario puede terminar el agente
  - multiplataforma: sólo Windows
"""
from __future__ import annotations

import argparse
import logging
import sys
import time
from pathlib import Path

import requests

from agent import collectors
from agent.api_client import ScoringClient
from agent.collectors import (
    Debouncer,
    EventFactory,
    FileSystemCollector,
    ProcessCollector,
    Signal,
)
from agent.config import AgentConfig
from agent.enforcement import Enforcer, EnforcementPolicy

logger = logging.getLogger("agent")


def build_parser() -> argparse.ArgumentParser:
    defaults = AgentConfig()
    p = argparse.ArgumentParser(description="Agente PEP local del PFI.")
    p.add_argument("--uid", default=defaults.uid,
                   help="identidad vigilada (clave de estado del motor)")
    p.add_argument("--country", default=defaults.country,
                   help="codigo de pais declarado por el agente")
    p.add_argument("--api-url", default=defaults.api_url, help="base URL de la API de scoring")
    p.add_argument("--api-key", default=defaults.api_key,
                   help="key para X-API-Key (default: env SCORING_ADMIN_KEY)")
    p.add_argument("--watch-dir", type=Path, default=defaults.watch_dir, help="carpeta vigilada")
    p.add_argument("--protected-path", type=Path, default=defaults.protected_path,
                   help="carpeta sobre la que se aplica la denegacion de acceso")
    p.add_argument("--poll-interval", type=float, default=defaults.poll_interval_sec,
                   help="segundos entre sondeos de procesos")
    p.add_argument("--hora-simulada", type=int, default=defaults.hora_simulada,
                   help="hora local argentina con la que se sellan los eventos "
                        "(default: hora real de la maquina)")
    p.add_argument("--dry-run-enforcement", action="store_true",
                   help="loguea las acciones sin ejecutarlas")
    p.add_argument("--revert", action="store_true",
                   help="restaura el acceso a la carpeta protegida y termina")
    return p


def config_from_args(args: argparse.Namespace) -> AgentConfig:
    return AgentConfig(
        uid=args.uid,
        country=args.country,
        api_url=args.api_url,
        api_key=args.api_key,
        watch_dir=args.watch_dir,
        protected_path=args.protected_path,
        poll_interval_sec=args.poll_interval,
        dry_run_enforcement=args.dry_run_enforcement,
        hora_simulada=args.hora_simulada,
    )


def build_enforcer(cfg: AgentConfig) -> Enforcer:
    policy = EnforcementPolicy(
        process_markers=cfg.process_markers,
        protected_path=cfg.protected_path,
        acl_backup_path=cfg.acl_backup_path,
    )
    return Enforcer(policy, dry_run=cfg.dry_run_enforcement)


def handle_signal(signal: Signal, factory: EventFactory, client: ScoringClient,
                  enforcer: Enforcer) -> None:
    """Envía una señal al PDP y aplica el veredicto localmente."""
    event = factory.build(signal)
    try:
        verdict = client.post_event(event)
    except requests.RequestException as exc:
        logger.error("No se pudo enviar el evento %s: %s", signal.event_type, exc)
        return

    nivel = verdict.get("nivel_sugerido")
    logger.info("%s -> score=%s nivel=%s cobertura=%s",
                signal.event_type, verdict.get("risk_score_hibrido"), nivel,
                verdict.get("cobertura"))

    if nivel is None:
        return
    for action in enforcer.apply(nivel):
        logger.warning("ENFORCEMENT (%s): %s", nivel, action)


def run(cfg: AgentConfig) -> int:
    cfg.validate()
    sources = (FileSystemCollector(cfg.watch_dir), ProcessCollector())
    debouncer = Debouncer(cfg.debounce_sec, cfg.max_events_per_minute)
    factory = EventFactory(cfg.uid,
                           collectors.country_provider(cfg.country, cfg.country_override_file),
                           collectors.time_provider(cfg.hora_simulada))
    enforcer = build_enforcer(cfg)

    logger.info("Agente PEP activo. uid=%s api=%s vigilando=%s dry_run=%s",
                cfg.uid, cfg.api_url, cfg.watch_dir, cfg.dry_run_enforcement)
    if cfg.hora_simulada is not None:
        logger.warning("Timestamps SIMULADOS: los eventos se sellan a las %02d:00 hora "
                       "argentina, no con la hora real de la maquina", cfg.hora_simulada)

    with ScoringClient(cfg.api_url, cfg.api_key) as client:
        try:
            handle_signal(Signal(collectors.SESSION_STARTED, {}, "session:start"),
                          factory, client, enforcer)
            while True:
                for source in sources:
                    for signal in source.poll():
                        if debouncer.allow(signal):
                            handle_signal(signal, factory, client, enforcer)
                time.sleep(cfg.poll_interval_sec)
        except KeyboardInterrupt:
            logger.info("Detencion solicitada")
            handle_signal(Signal(collectors.SESSION_ENDED, {}, "session:end"),
                          factory, client, enforcer)
    return 0


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
    args = build_parser().parse_args(argv)
    cfg = config_from_args(args)

    if args.revert:
        actions = build_enforcer(cfg).revert()
        cfg.country_override_file.unlink(missing_ok=True)
        actions.append(f"pais simulado limpiado ({cfg.country_override_file.name})")
        for action in actions:
            logger.info("%s", action)
        return 0

    try:
        return run(cfg)
    except ValueError as exc:
        logger.error("Configuracion invalida: %s", exc)
        return 1


if __name__ == "__main__":
    sys.exit(main())
