"""Helper de presentacion compartido por las 6 escenas de demo grabada.

Sin logica de negocio de scoring: formatea banners de narracion en vivo, abre
el dashboard en el navegador, y arma el reporte_auditoria() de cierre de cada
escena (checklist de infraestructura/limpieza + secuencia de niveles
observada). Las verificaciones de reporte_auditoria son llamadas HTTP/icacls
de solo lectura hechas al cierre de la corrida -- nunca deciden nivel de
riesgo ni accion, solo documentan lo que ya paso. Pensado para grabacion en
camara -- ver docs/general/hoja_comandos_demo_grabada.md para el guion
completo de las 6 escenas que lo importan.
"""
from __future__ import annotations

import argparse
import os
import sys
import subprocess
import time
import webbrowser
from dataclasses import dataclass, field
from pathlib import Path

import requests

TOTAL_ESCENAS = 6
# 127.0.0.1, no "localhost" (Windows resuelve localhost lento, ver CLAUDE.md)
DASHBOARD_URL_DEFAULT = "http://127.0.0.1:5173"


def banner_escena(n_escena: int, paso: int, texto: str, *, total_escenas: int = TOTAL_ESCENAS) -> None:
    """Banner uniforme de narracion: 'ESCENA n/total - Paso m: texto'."""
    linea = f"ESCENA {n_escena}/{total_escenas} - Paso {paso}: {texto}"
    ancho = max(60, len(linea) + 4)
    print()
    print("=" * ancho)
    print(f"  {linea}")
    print("=" * ancho, flush=True)


def abrir_dashboard(url: str, *, no_abrir: bool = False) -> None:
    """Abre `url` en el navegador default. Nunca rompe la escena si falla."""
    if no_abrir:
        print(f"  (navegador: no se abre, --no-abrir-navegador. URL: {url})", flush=True)
        return
    print(f"  Abriendo dashboard en el navegador: {url}", flush=True)
    try:
        abierto = webbrowser.open(url)
        if not abierto:
            print("  (no se pudo abrir automaticamente; abrir manualmente la URL de arriba)", flush=True)
    except Exception as exc:  # noqa: BLE001 - presentacion, nunca debe romper la demo
        print(f"  (fallo al abrir el navegador automaticamente: {exc}; abrir manualmente)", flush=True)


def agregar_flags_navegador(parser: argparse.ArgumentParser) -> None:
    """Agrega --dashboard-url y --no-abrir-navegador a un parser existente."""
    parser.add_argument("--dashboard-url", default=DASHBOARD_URL_DEFAULT,
                         help="base URL del dashboard frontend (default: %(default)s)")
    parser.add_argument("--no-abrir-navegador", dest="abrir_navegador", action="store_false",
                         default=True,
                         help="no abrir el navegador automaticamente al arrancar la escena")


def abrir_explorer(carpeta: Path, *, no_abrir: bool = False) -> None:
    """Abre el Explorador de Windows en `carpeta`. Nunca rompe la escena si falla.

    Posicion de ventana no se automatiza: Explorer persiste posicion/tamano por
    carpeta entre corridas, asi que alcanza con acomodarla una vez en el ensayo.
    Orden de columna (ej. "Fecha de modificacion" descendente) tampoco se
    automatiza por el mismo motivo: Windows lo persiste por carpeta una vez
    fijado a mano con un clic en el header -- no hay flag de CLI de explorer.exe
    para forzarlo, y la unica via programatica seria escribir claves de registro
    no documentadas (BagMRU), fragil entre builds. Fijarlo una vez en el ensayo.
    Refresh en vivo tampoco se automatiza: NTFS local refresca solo via
    ReadDirectoryChangesW -- confirmar en corrida real, no asumir.
    """
    if no_abrir:
        print(f"  (explorer: no se abre, --no-abrir-explorer. Carpeta: {carpeta})", flush=True)
        return
    carpeta.mkdir(parents=True, exist_ok=True)
    print(f"  Abriendo Explorador de Windows en: {carpeta}", flush=True)
    try:
        # explorer.exe devuelve returncode 1 incluso al abrir bien (rareza de
        # Windows) -- no chequear returncode, solo capturar fallo de spawn.
        subprocess.Popen(["explorer.exe", str(carpeta)])
    except Exception as exc:  # noqa: BLE001 - presentacion, nunca debe romper la demo
        print(f"  (fallo al abrir el explorador automaticamente: {exc}; abrir manualmente)", flush=True)


def agregar_flag_explorer(parser: argparse.ArgumentParser) -> None:
    """Agrega --no-abrir-explorer a un parser existente."""
    parser.add_argument("--no-abrir-explorer", dest="abrir_explorer", action="store_false",
                         default=True,
                         help="no abrir el Explorador de Windows automaticamente al arrancar la escena")


def agregar_flag_reporte(parser: argparse.ArgumentParser) -> None:
    """Agrega --no-guardar-reporte a un parser existente."""
    parser.add_argument("--no-guardar-reporte", dest="guardar_reporte", action="store_false",
                         default=True,
                         help="no guardar el reporte_auditoria en docs/general/reportes/ (igual se imprime)")


# ---------------------------------------------------------------------------
# reporte_auditoria: reporte estructurado de cierre de escena.
# ---------------------------------------------------------------------------

REPO_DIR_NARRACION = Path(__file__).resolve().parent.parent
REPORTES_DIR = REPO_DIR_NARRACION / "docs" / "general" / "reportes"

ESCENA_SLUGS = {
    1: "1_caso_bajo_riesgo",
    2: "2_demo_exfil",
    3: "3_caso_app_no_monitoreada",
    4: "4_catalogo_acciones",
    5: "5_caso_conexion_red",
    6: "6_demo_umbrales_config",
}


@dataclass
class TransicionNivel:
    """Un cambio de nivel observado durante el polling -- no cada evento."""

    timestamp: str
    nivel: str | None
    score: float | None
    accion_id: str | None


@dataclass
class ItemLimpieza:
    """Un chequeo de limpieza de cierre (reset/overrides/ACL/notif/acciones).

    `verificado`: None = no verificado en esta corrida, True/False = resultado
    real de un GET/chequeo posterior (nunca un valor asumido).
    """

    nombre: str
    aplica: bool
    accion: str
    verificado: bool | None
    fuente: str


@dataclass
class AuditoriaEscena:
    """Estado acumulado durante una corrida, consumido por reporte_auditoria().

    Los scripts de escena lo crean con iniciar_auditoria() y lo van llenando
    con registrar_transicion()/verificar_*() a medida que corre la escena --
    reporte_auditoria() solo lee lo que ya se junto, nunca inventa un campo
    que no se registro en el momento.
    """

    escena: int
    nombre: str
    uid: str | None
    api_url: str
    comando_agente: str | None = None
    argv: list[str] = field(default_factory=lambda: list(sys.argv))
    inicio_ts: float = field(default_factory=time.time)
    fin_ts: float | None = None
    transiciones: list[TransicionNivel] = field(default_factory=list)
    sub_secuencias: dict[str, list[TransicionNivel]] = field(default_factory=dict)
    eventos_antes: int | None = None
    eventos_despues: int | None = None
    no_notify: bool = False
    notif_original: dict | None = None
    limpieza: list[ItemLimpieza] = field(default_factory=list)
    anomalias: list[str] = field(default_factory=list)


def iniciar_auditoria(
    escena: int, nombre: str, *, uid: str | None, api_url: str, comando_agente: str | None = None
) -> AuditoriaEscena:
    """Arranca el registro de auditoria de una corrida. Llamar justo despues
    del primer banner_escena() del script."""
    return AuditoriaEscena(escena=escena, nombre=nombre, uid=uid, api_url=api_url, comando_agente=comando_agente)


def registrar_transicion(
    run: AuditoriaEscena, nivel: str | None, score: float | None, accion_id: str | None,
    *, sub_secuencia: str | None = None,
) -> None:
    """Agrega una transicion de nivel al historial. Se llama dentro de un
    `if nivel != anterior:` que ya existe en cada loop de polling -- no
    cambia el intervalo de sondeo ni ninguna condicion de corte."""
    item = TransicionNivel(timestamp=time.strftime("%H:%M:%S"), nivel=nivel, score=score, accion_id=accion_id)
    if sub_secuencia is not None:
        run.sub_secuencias.setdefault(sub_secuencia, []).append(item)
    else:
        run.transiciones.append(item)


def verificar_health(api_url: str) -> dict:
    """GET /health de solo lectura, nunca lanza excepcion."""
    try:
        resp = requests.get(f"{api_url}/health", timeout=5)
        resp.raise_for_status()
        data = resp.json()
        return {"ok": True, "redis_modo": data.get("redis_modo"), "detalle": f"status={data.get('status')}"}
    except requests.RequestException as exc:
        return {"ok": False, "redis_modo": None, "detalle": f"GET {api_url}/health fallo: {exc}"}


def verificar_reset_uid(
    run: AuditoriaEscena, api_url: str, uid: str, api_key: str | None,
    *, hecho: bool, etiqueta: str | None = None, omitido: str = "reset omitido (--no-reset)",
) -> None:
    """Confirma un reset de uid con un GET posterior (404 = confirmado limpio),
    no solo que se llamo el POST /reset."""
    nombre = f"reset uid ({etiqueta})" if etiqueta else "reset uid"
    if not hecho:
        run.limpieza.append(ItemLimpieza(nombre, True, omitido, None, ""))
        return
    try:
        resp = requests.get(f"{api_url}/usuarios/{uid}/score", headers={"X-API-Key": api_key}, timeout=10)
    except requests.RequestException as exc:
        run.limpieza.append(ItemLimpieza(
            nombre, True, f"POST /usuarios/{uid}/reset ejecutado", None,
            f"GET /usuarios/{uid}/score fallo: {exc}",
        ))
        return
    if resp.status_code == 404:
        run.limpieza.append(ItemLimpieza(
            nombre, True, f"POST /usuarios/{uid}/reset ejecutado", True,
            f"GET /usuarios/{uid}/score -> 404 tras reset",
        ))
    elif resp.status_code == 200:
        run.limpieza.append(ItemLimpieza(
            nombre, True, f"POST /usuarios/{uid}/reset ejecutado", False,
            f"GET /usuarios/{uid}/score -> 200 (uid con estado tras reset)",
        ))
    else:
        run.limpieza.append(ItemLimpieza(
            nombre, True, f"POST /usuarios/{uid}/reset ejecutado", None,
            f"GET /usuarios/{uid}/score -> status inesperado {resp.status_code}",
        ))


def verificar_overrides_vpn(
    run: AuditoriaEscena, country_file: Path, islocalip_file: Path,
    *, vpn_usado: bool, revertir_por_diseno: bool,
) -> None:
    """Chequea si quedaron archivos de override de pais/IP colgados.

    `revertir_por_diseno=True` es el caso de demo_exfil.py/caso_conexion_red.py
    con --vpn: no revertir es el comportamiento documentado, no una anomalia.
    """
    existe = country_file.exists() or islocalip_file.exists()
    fuente = f"{country_file.name}.exists() or {islocalip_file.name}.exists() = {existe}"
    if not vpn_usado:
        if existe:
            run.limpieza.append(ItemLimpieza(
                "overrides pais/IP", True,
                "override colgado de otra corrida (esta escena no uso VPN)", False, fuente,
            ))
            run.anomalias.append("quedo un override de pais/IP activo en una escena que no usa VPN")
        else:
            run.limpieza.append(ItemLimpieza(
                "overrides pais/IP", False, "no aplica (VPN no usada en esta corrida)", None, fuente,
            ))
        return
    if revertir_por_diseno:
        run.limpieza.append(ItemLimpieza(
            "overrides pais/IP", True,
            "no revertido, por diseno de este script (agent.main --revert aparte)",
            True if existe else None, fuente,
        ))
        return
    if existe:
        run.limpieza.append(ItemLimpieza(
            "overrides pais/IP", True, "deberia haberse revertido y no se revirtio", False, fuente,
        ))
        run.anomalias.append("override de pais/IP no se revirtio pese a que este script si lo hace por diseno")
    else:
        run.limpieza.append(ItemLimpieza("overrides pais/IP", True, "revertido", True, fuente))


def verificar_acl_carpeta(run: AuditoriaEscena, carpeta: Path | None) -> None:
    """Prueba acceso real a la carpeta vigilada (no parsea texto de icacls):
    un `icacls /deny ...F` se muestra en la salida como `(N)`, no como
    `"(DENY)"` -- un chequeo de substring sobre ese texto nunca detecta la
    denegacion real que aplica `agent/enforcement.py`. Mismo probe funcional
    que ya usa `Enforcer._deny_vigente` (intentar listar, atrapar
    PermissionError) en vez de confiar en el formato de salida de icacls."""
    if carpeta is None:
        run.limpieza.append(ItemLimpieza("ACL carpeta", False, "no aplica a esta escena", None, ""))
        return
    try:
        with os.scandir(carpeta) as entries:
            next(entries, None)
        tiene_deny = False
    except PermissionError:
        tiene_deny = True
    except OSError as exc:
        run.limpieza.append(ItemLimpieza("ACL carpeta", True, "no se pudo verificar", None, f"acceso fallo: {exc}"))
        return
    if tiene_deny:
        run.limpieza.append(ItemLimpieza(
            "ACL carpeta", True, "restriccion DENY detectada en la carpeta", False, f"os.scandir({carpeta})",
        ))
        run.anomalias.append(
            f"acceso denegado a {carpeta} -- inesperado, esta escena corre con "
            "--dry-run-enforcement"
        )
    else:
        run.limpieza.append(ItemLimpieza(
            "ACL carpeta", True, "sin restriccion DENY detectada (esperado, dry-run-enforcement)",
            True, f"os.scandir({carpeta})",
        ))


def _verificar_config_restaurado(
    run: AuditoriaEscena, nombre: str, endpoint: str, api_url: str, api_key: str | None, original: dict | None,
) -> None:
    if original is None:
        run.limpieza.append(ItemLimpieza(nombre, False, "no aplica a esta escena", None, ""))
        return
    try:
        resp = requests.get(f"{api_url}{endpoint}", headers={"X-API-Key": api_key}, timeout=10)
        resp.raise_for_status()
        releido = resp.json()
    except requests.RequestException as exc:
        run.limpieza.append(ItemLimpieza(
            nombre, True, "restaurado tras la corrida", None, f"GET {endpoint} fallo: {exc}",
        ))
        return
    if releido == original:
        run.limpieza.append(ItemLimpieza(
            nombre, True, "restaurado tras la corrida", True, f"GET {endpoint} coincide con el original",
        ))
    else:
        run.limpieza.append(ItemLimpieza(
            nombre, True, "restaurado tras la corrida", False,
            f"GET {endpoint} no coincide con el original ({releido} != {original})",
        ))


def verificar_notif_restaurado(
    run: AuditoriaEscena, api_url: str, api_key: str | None, original: dict | None
) -> None:
    """Mismo patron que demo_umbrales_config.py: restaurar + GET + comparar."""
    _verificar_config_restaurado(run, "notif_niveles", "/config/notificaciones", api_url, api_key, original)


def verificar_config_acciones_restaurado(
    run: AuditoriaEscena, api_url: str, api_key: str | None, original: dict | None
) -> None:
    _verificar_config_restaurado(run, "config acciones", "/config/acciones", api_url, api_key, original)


def _fmt_duracion(segundos: float) -> str:
    m, s = divmod(int(max(segundos, 0)), 60)
    return f"{m:02d}:{s:02d}"


def _fmt_transicion(t: TransicionNivel) -> str:
    score_txt = f"{t.score:.1f}" if isinstance(t.score, (int, float)) else "?"
    return f"    {t.timestamp}  nivel={(t.nivel or '?'):<8} score={score_txt:<6} accion_id={t.accion_id or '?'}"


def _fmt_limpieza(item: ItemLimpieza) -> str:
    if not item.aplica:
        return f"  {item.nombre}: no aplica a esta escena"
    if item.verificado is True:
        estado = "verificado OK"
    elif item.verificado is False:
        estado = "verificado, DISCREPANCIA"
    else:
        estado = "no verificado en esta corrida"
    linea = f"  {item.nombre}: {item.accion} - {estado}"
    if item.fuente:
        linea += f"  (fuente: {item.fuente})"
    return linea


ESCENAS_SIN_AGENTE_CENTRAL = {6}  # umbrales configurables: uid=None, no depende del agente


def reporte_auditoria(run: AuditoriaEscena, *, api_key: str | None = None, guardar: bool = True) -> str:
    """Arma, imprime y (por default) guarda el reporte de cierre de la
    escena. Nunca lanza excepcion -- corre en un finally, no puede romper el
    cierre real de la escena. Devuelve el texto armado."""
    run.fin_ts = time.time()
    health = verificar_health(run.api_url)

    if run.eventos_antes is not None and run.eventos_despues is not None:
        agente_corrio: bool | None = run.eventos_despues > run.eventos_antes
        agente_fuente = (
            f"GET /usuarios/{run.uid}/eventos-recientes: {run.eventos_antes} -> {run.eventos_despues} eventos"
        )
        if agente_corrio is False and run.escena not in ESCENAS_SIN_AGENTE_CENTRAL:
            run.anomalias.append(
                "agente no genero eventos nuevos durante la corrida (eventos-recientes: "
                f"{run.eventos_antes} -> {run.eventos_despues}, sin crecer)"
            )
    else:
        agente_corrio = None
        agente_fuente = ""

    notif_vigente: dict | None = None
    if run.uid is not None:
        try:
            resp = requests.get(f"{run.api_url}/config/notificaciones", headers={"X-API-Key": api_key}, timeout=5)
            resp.raise_for_status()
            notif_vigente = resp.json()
        except requests.RequestException:
            notif_vigente = None

    ancho = 64
    lineas: list[str] = []
    lineas.append("=" * ancho)
    lineas.append(f"  REPORTE DE AUDITORIA - ESCENA {run.escena}: {run.nombre}")
    lineas.append("=" * ancho)
    lineas.append("")

    lineas.append("## 1. Identificacion")
    lineas.append(f"  escena:              {run.escena}/{TOTAL_ESCENAS} - {run.nombre}")
    lineas.append(f"  comando del script:  {' '.join(run.argv)}")
    lineas.append(f"  uid:                 {run.uid or 'no aplica a esta escena'}")
    if run.comando_agente:
        lineas.append(
            "  comando del agente:  no verificado en esta corrida (comando sugerido impreso: "
            f"\"{run.comando_agente}\")"
        )
    elif run.uid is None:
        lineas.append("  comando del agente:  no aplica a esta escena")
    else:
        lineas.append(
            "  comando del agente:  no aplica (este script no imprime un comando, asume el "
            "agente ya corriendo en otra terminal)"
        )
    lineas.append(f"  inicio:              {time.strftime('%H:%M:%S', time.localtime(run.inicio_ts))}")
    lineas.append(f"  fin:                 {time.strftime('%H:%M:%S', time.localtime(run.fin_ts))}")
    lineas.append(f"  duracion:            {_fmt_duracion(run.fin_ts - run.inicio_ts)}")
    lineas.append("")

    lineas.append("## 2. Infraestructura real")
    lineas.append("  agente separado (no in-process): si (estructural: este script nunca lanza el agente in-process)")
    lineas.append(f"  API por HTTP real:   si (fuente: todas las llamadas de este script son requests.* contra {run.api_url})")
    if health["ok"]:
        lineas.append(f"  redis_modo durante la corrida: {health['redis_modo']}  (fuente: GET /health al cierre)")
    else:
        lineas.append(f"  redis_modo durante la corrida: no verificado ({health['detalle']})")
    if agente_corrio is None:
        lineas.append("  agente corrio esta vez (eventos): no verificado en esta corrida")
    else:
        lineas.append(f"  agente corrio esta vez (eventos): {'si' if agente_corrio else 'no'}  (fuente: {agente_fuente})")
    lineas.append("")

    lineas.append("## 3. Secuencia de niveles observada")
    if run.uid is None:
        lineas.append("  no aplica a esta escena")
    elif run.sub_secuencias:
        for nombre_sub, items in run.sub_secuencias.items():
            lineas.append(f"  [{nombre_sub}]")
            if items:
                lineas.extend(_fmt_transicion(t) for t in items)
            else:
                lineas.append("    (sin transiciones registradas)")
    elif run.transiciones:
        lineas.extend(_fmt_transicion(t) for t in run.transiciones)
    else:
        lineas.append("  (sin transiciones registradas en esta corrida)")
    lineas.append("")

    lineas.append("## 4. Accion(es) disparada(s)")
    todas = (
        [t for items in run.sub_secuencias.values() for t in items]
        if run.sub_secuencias else run.transiciones
    )
    if run.uid is None:
        lineas.append("  no aplica a esta escena")
    elif todas:
        lineas.extend(f"    {t.timestamp}  nivel={(t.nivel or '?'):<8} accion_id={t.accion_id or '?'}" for t in todas)
    else:
        lineas.append("  (sin acciones registradas en esta corrida)")
    lineas.append("  enforcement real vs dry-run: no verificado en esta corrida")
    lineas.append("")

    lineas.append("## 5. Notificaciones")
    if run.uid is None:
        lineas.append("  no aplica a esta escena")
    elif notif_vigente is not None:
        lineas.append(f"  notif_niveles vigente: {notif_vigente.get('notif_niveles')}  (fuente: GET /config/notificaciones al cierre)")
        lineas.append(f"  --no-notify:            {'si' if run.no_notify else 'no'}")
        niveles_on = [n for n, on in notif_vigente.get("notif_niveles", {}).items() if on]
        if run.no_notify:
            lineas.append("  email disparado:        no deberia (notif_niveles desactivado durante la corrida)")
        elif niveles_on:
            lineas.append(
                f"  email disparado:        posible (niveles {niveles_on} con notif_niveles=True) - "
                "no verificado en esta corrida"
            )
        else:
            lineas.append("  email disparado:        no deberia (ningun nivel en True)")
    else:
        lineas.append("  notif_niveles vigente: no verificado en esta corrida (fallo GET /config/notificaciones)")
    lineas.append("")

    lineas.append("## 6. Limpieza")
    if run.limpieza:
        lineas.extend(_fmt_limpieza(item) for item in run.limpieza)
    else:
        lineas.append("  no aplica a esta escena")
    lineas.append("")

    lineas.append("## 7. Anomalias")
    if run.anomalias:
        lineas.extend(f"  - {a}" for a in run.anomalias)
    else:
        lineas.append("  (ninguna)")
    lineas.append("=" * ancho)

    texto = "\n".join(lineas)
    try:
        print()
        print(texto, flush=True)
    except Exception:  # noqa: BLE001 - reporte, nunca debe romper el cierre de la escena
        pass

    if guardar:
        try:
            REPORTES_DIR.mkdir(parents=True, exist_ok=True)
            slug = ESCENA_SLUGS.get(run.escena, f"{run.escena}_escena")
            marca = time.strftime("%Y%m%d_%H%M%S", time.localtime(run.inicio_ts))
            destino = REPORTES_DIR / f"{slug}_{marca}.md"
            destino.write_text(texto + "\n", encoding="utf-8")
            print(f"  (reporte guardado en {destino})", flush=True)
        except Exception as exc:  # noqa: BLE001 - reporte, nunca debe romper el cierre de la escena
            print(f"  (no se pudo guardar el reporte: {exc})", flush=True)

    return texto
