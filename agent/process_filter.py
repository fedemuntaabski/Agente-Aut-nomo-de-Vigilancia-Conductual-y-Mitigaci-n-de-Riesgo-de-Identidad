"""Filtro de selección de proceso compartido (M2).

El mismo criterio -excluir PID propio, exigir mismo usuario de SO, exigir
marcador de `process_markers` en el cmdline- se usaba casi verbatim en
`Enforcer._terminate_marked_processes`, `Enforcer._suspend_marked_processes`
(`agent/enforcement.py`) y `NetworkCollector._matched_pids`
(`agent/collectors.py`). Este módulo es el único lugar que decide ese
criterio; los tres call-sites llaman a `matches_process_filter`.

No atrapa excepciones: `proc.username()`/`proc.cmdline()` pueden tirar
`psutil.Error`/`OSError` (proceso que desaparece a mitad de lectura). Se
asume, igual que antes del refactor, que quien llama ya envuelve esto en su
propio `try/except` por-proceso.
"""
from __future__ import annotations

import psutil

NETWORK_SCOPE_MARKED = "marked"
NETWORK_SCOPE_ALL = "all"


def _normalized_account_name(value: str | None) -> str:
    account = (value or "").strip().lower()
    if "\\" in account:
        account = account.rsplit("\\", 1)[1]
    if "/" in account:
        account = account.rsplit("/", 1)[1]
    return account


def matches_process_filter(proc: psutil.Process, own_pid: int, own_user: str,
                           markers: tuple[str, ...], scope: str = NETWORK_SCOPE_MARKED) -> bool:
    """Mismo criterio exacto que usaban los tres call-sites antes del refactor."""
    if proc.pid == own_pid:
        return False
    if _normalized_account_name(proc.username()) != own_user:
        return False
    if scope == NETWORK_SCOPE_ALL:
        return True
    cmdline = " ".join(proc.cmdline() or [])
    return any(marker in cmdline for marker in markers)
