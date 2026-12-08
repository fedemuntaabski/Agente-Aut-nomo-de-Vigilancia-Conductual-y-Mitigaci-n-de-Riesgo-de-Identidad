"""Orquestador del score híbrido en tiempo real: combina IsoForest + LSTM,
aplica la regla de piso y el decaimiento exponencial (Fase 6).

Maneja el cierre de día calendario que la Decisión B necesita: la fórmula de
decaimiento (`_score_common.apply_temporal_decay`) fue validada con una
observación por día, así que el "ancla" (`hybrid_anchor`) solo avanza cuando
el día efectivamente cierra (llega el primer evento de un día distinto).
Cada evento dentro del mismo día calcula un score PROVISIONAL plegando el
acumulado parcial de hoy sobre el ancla del último día cerrado, sin persistir
ese resultado como nueva ancla — así el endpoint es reactivo evento a evento
sin romper la recursión del decaimiento.
"""
from __future__ import annotations

import logging
import os
import time
from collections import deque
from dataclasses import asdict
from datetime import datetime

from app.scoring.artifacts import Artifacts, score_common
from app.scoring.config_store import (
    get_acciones, get_notif_niveles, get_umbral_aprendizaje, get_umbrales, tipos_declarados,
)
from app.scoring.coverage import COBERTURA_COMPLETA, COBERTURA_PARCIAL, COBERTURA_SIN_SCORE, determine_coverage
from app.scoring.explainability import DIRECCION_DEBAJO, DIRECCION_ENCIMA, FeatureContribucion, explicar_features
from app.scoring.features import (
    ISOFOREST_FEATURE_COLS,
    columnas,
    compute_lstm_event_features,
    feature_set_de,
    location_country,
    parse_event_time,
    zona_horaria,
)
from app.scoring.drift_service import check_and_rotate_anchor
from app.scoring.history_store import registrar_evento_crudo, write_closed_day, write_drift_alerts
from app.scoring.iam_service import resolver_rol_departamento, sincronizar_riesgo_iam
from app.scoring.isoforest_service import feature_dict_desde, score_isoforest, update_daily_aggregate
from app.scoring.lstm_service import LstmUserRisk, compute_lstm_user_risk, update_lstm_buffer
from app.scoring import calibracion_service, cola_service, exposicion_service, linea_base_service, markov_service, novedad_service, ubicacion_service, umbral_movil_service
from app.scoring.notifications import notificar_admin_si_corresponde
from app.scoring.personal_baseline_service import blend_con_personal, personal_risk_percentile, update_personal_baseline
from app.scoring.redis_state import (
    ContinuityState,
    HybridAnchorState,
    UserScoringState,
    load_state,
    push_recent_event,
    update_state,
)

logger = logging.getLogger(__name__)

SERVICE_ACCOUNT_VOLUME_THRESHOLD = 500_000

# RF 2.5: ultimas N=100 muestras de latencia de process_event() (ms), en
# memoria de proceso -- se resetea en cada reinicio, sin lock (proceso unico
# sin --workers). Se mide process_event() completo, no solo `_mutate`,
# porque `_mutate` puede correr mas de una vez por reintento WATCH/MULTI/EXEC
# de `update_state` y no seria "una muestra por evento"; process_event() en
# cambio tiene un unico entry/return y representa la demora end-to-end
# (calculo + I/O Redis + escrituras Postgres + notificacion) que el agente
# efectivamente espera en POST /eventos -- la lectura mas fiel de RNF-01.
_LATENCIA_SCORING_MS: deque[float] = deque(maxlen=100)


def _registrar_latencia_scoring(ms: float) -> None:
    _LATENCIA_SCORING_MS.append(ms)


def obtener_metricas_latencia_scoring() -> dict:
    """RF 2.5: promedio y p95 on-the-fly sobre las muestras acumuladas.
    Con menos de 2 muestras no hay percentil que tenga sentido -- se
    devuelve None explicito en vez de un numero enganoso."""
    n = len(_LATENCIA_SCORING_MS)
    if n < 2:
        return {"muestras": n, "promedio_ms": None, "p95_ms": None}
    muestras = sorted(_LATENCIA_SCORING_MS)
    promedio = sum(muestras) / n
    idx_p95 = min(n - 1, -(-95 * n // 100) - 1)  # ceil(0.95 * n) - 1
    return {
        "muestras": n,
        "promedio_ms": round(promedio, 2),
        "p95_ms": round(muestras[idx_p95], 2),
    }

ACCION_SUGERIDA = {
    "bajo": "Sin accion. Comportamiento dentro de lo esperado.",
    "medio": "Registrar para revision periodica. Sin alerta activa.",
    "alto": "Alertar a equipo de seguridad. Revision manual.",
    "critico": "Alerta inmediata y restriccion preventiva de permisos hasta revision.",
}
ACCION_FUERA_DE_ALCANCE = "Fuera de alcance del scoring."

# Accion 1 (modo "usuario nuevo"): uids con pocos eventos reciben enforcement mas
# suave para evitar terminar_procesos/terminar_y_denegar en los primeros eventos por
# regla_piso + anomalia de horario en un uid sin baseline propio.
#
# RF-24/25: el umbral de eventos que define "usuario en aprendizaje" es
# runtime-configurable via PUT/GET /config/aprendizaje
# (config_store.get_umbral_aprendizaje/set_umbral_aprendizaje, default=20 --
# justificado con datos reales de poblacion. Ya no vive como constante en
# este modulo -- se lee de config_store en cada evento (mismo patron que
# umbrales/acciones/notif_niveles, ver get_umbrales()/get_acciones() abajo).
ACCION_USUARIO_NUEVO = "alertar"
ACCION_SIN_MAPEO = "alertar"


# Item 10 (docs/evaluacion_comparticion_20261209/03_preregistro_mejoras.md): con SCORING_CRITICO_DOS_SENALES=1,
# la accion de critico (destructiva en el host) exige dos senales independientes; con una sola, la accion de alto.
SCORE_SENAL_CRITICO = 90.0


def critico_dos_senales() -> bool:
    return os.environ.get("SCORING_CRITICO_DOS_SENALES", "").strip() == "1"


def senales_critico(pais_nuevo: str | None, exposicion: str | None, risk_score_hibrido: float) -> list[str]:
    return ([f"ubicación nueva ({pais_nuevo})"] if pais_nuevo else []) + (["exposición"] if exposicion else []) + (
        [f"score >= {SCORE_SENAL_CRITICO:g}"] if risk_score_hibrido >= SCORE_SENAL_CRITICO else [])


def _accion_para_nivel(nivel_sugerido: str) -> str:
    """Defensa ante un `acciones` desalineado con `umbrales` (no deberia
    pasar desde la validacion de PUT /config/umbrales, pero un estado viejo
    en Redis puede tenerlo): antes era KeyError -> HTTP 400 y el evento no
    se persistia."""
    accion_id = get_acciones().get(nivel_sugerido)
    if accion_id is None:
        logger.warning(
            "Nivel %r sin accion configurada en acciones, se usa %r", nivel_sugerido, ACCION_SIN_MAPEO
        )
        return ACCION_SIN_MAPEO
    return accion_id

# Fase 2a, blend del baseline personal: peso maximo que el riesgo personal
# puede alcanzar en el blend con el riesgo poblacional, una vez que
# total_events >= N_MIN. N_MIN reusa el umbral de aprendizaje configurado
# (get_umbral_aprendizaje(), no una constante propia) -- pedido explicito del
# encargo original de Fase 2a, vigente tambien tras RF-24/25.
# W_PERSONAL_MAX=0.7 es un default sin evidencia empirica propia -- mismo
# criterio de transparencia que w_iso/vida_media_dias/regla_piso (docs/contexto/decisiones.md,
# "Configuracion: fija vs runtime"), no un valor calibrado.
W_PERSONAL_MAX = 0.7


def _peso_personal(total_events: int, umbral_aprendizaje: int) -> float:
    return min(total_events / umbral_aprendizaje, 1.0) * W_PERSONAL_MAX


# XAI: 4 campos de solo lectura agregados a EventoScoreOut. Funciones puras para que
# routes.py:get_score() pueda derivar los mismos 4 campos sin duplicar la
# logica -- ese endpoint es el que realmente alimenta el dashboard (poll cada
# POLL_INTERVAL_MS), _mutate() de aca abajo solo corre en POST /eventos.
def w_iso_efectivo(coverage: str, artifacts: Artifacts) -> float:
    if artifacts.nudos_iso is not None:
        return 1.0
    return artifacts.config["w_iso"] if coverage == COBERTURA_COMPLETA else 1.0


def regla_piso_aplicada(risk_score_hibrido: float, nivel_sugerido: str, umbrales: dict) -> bool:
    """Una regla subio el nivel por encima del que da el score (la puerta de linea base, que lo baja, no cuenta)."""
    nivel_base = score_common.assign_nivel(risk_score_hibrido, umbrales)
    orden = [n for n, _ in sorted(umbrales.items(), key=lambda kv: kv[1][0])]
    return orden.index(nivel_sugerido) > orden.index(nivel_base)


def personal_baseline_n(personal_baseline) -> int | None:
    n = personal_baseline.iso[ISOFOREST_FEATURE_COLS[0]].n
    return n if n > 0 else None


def construir_motivo(regla_piso_aplicada: bool, w_iso_efectivo: float, accion_atenuada: bool,
                     tercer_modelo: bool = False, iso_solo: bool = False, con_historia: bool = True) -> str:
    partes = []
    if regla_piso_aplicada:
        partes.append("Piso aplicado")
    if iso_solo:
        partes.append("Score ISO calibrado" if con_historia else "Score 100% ISO: menos de 3 dias de historia")
    elif tercer_modelo:
        partes.append("Score ISO/Markov (maximo calibrado)" if w_iso_efectivo != 1.0
                      else "Score 100% ISO: perfil Markov sin historia suficiente")
    elif w_iso_efectivo == 1.0:
        partes.append("Score ajustado 100% a ISO por cobertura parcial")
    else:
        partes.append("Score combinado ISO/LSTM")
    if accion_atenuada:
        partes.append("Usuario en período de aprendizaje (acción ablandada)")
    return ". ".join(partes) + "."

# Excepcion a Accion 1 (usuario nuevo): eventos originados en el recurso ya
# marcado como sensible (FileSystemCollector, agent/collectors.py:54-57,
# vigila EXCLUSIVAMENTE DEMO_ROOT/confidencial por agent/config.py:19-21 y
# config.validate() en config.py:123-127) no se ablandan aunque el uid sea
# nuevo: el motivo de Accion 1 es no sobre-reaccionar sin baseline, no bajar
# la guardia justo sobre el recurso que la demo protege.
# No hay campo categoria/colector en EventoIn (schemas.py:8-17) para este
# colector: el tipo de evento es la unica senal de origen disponible.
# La excepcion afecta SOLO a la atenuacion de accion_id (accion_atenuada), no
# al estado en_aprendizaje.
EVENTOS_RECURSO_SENSIBLE = {"file_created", "file_written", "file_renamed", "file_deleted"}


def accion_atenuada(en_aprendizaje: bool, tipo_evento: str | None) -> bool:
    """True si a este evento se le fuerza la accion suave (Accion 1): el uid
    esta en aprendizaje (estado) y el evento no es sobre recurso sensible
    (evento). Es lo unico que depende del tipo de evento; en_aprendizaje no."""
    return en_aprendizaje and tipo_evento not in EVENTOS_RECURSO_SENSIBLE

# Identificador canonico de la accion, para que el agente (PEP) la ejecute sin
# parsear el texto libre de ACCION_SUGERIDA (pensado para mostrarse en UI, no
# para logica de negocio). Configurable via PUT /config/acciones
# (config_store.get_acciones/set_acciones); default en
# config_store.ACCIONES_DEFAULT. Contrato documentado en
# docs/agente/arquitectura_agent.md.


def _fold_in_closed_day(
    anchor: HybridAnchorState, closed_day_date: str, closed_day_score: float, vida_media_dias: float
) -> HybridAnchorState:
    if anchor.date is None:
        return HybridAnchorState(date=closed_day_date, score=closed_day_score)
    decayed = score_common.apply_temporal_decay(
        [anchor.date, closed_day_date], [anchor.score, closed_day_score], vida_media_dias
    )
    return HybridAnchorState(date=closed_day_date, score=float(decayed[1]))


def _derivar_detalle(event: dict) -> str | None:
    """String corto para mostrar en el panel de eventos recientes, derivado
    de los campos que el evento ya trae en 'params' (sin ampliar el contrato:
    agent/collectors.py nunca manda cmdline ni ruta completa, solo nombre de
    archivo/proceso)."""
    tipo = event["type"]
    params = event.get("params") or {}
    if tipo in ("file_created", "file_written", "file_deleted", "file_renamed"):
        return params.get("file")
    if tipo in ("app_enabled", "app_disabled"):
        return params.get("process")
    if tipo == "public_share_accessed":
        ip = params.get("ip_remota")
        puerto = params.get("puerto_remoto")
        return f"{ip}:{puerto}" if ip else None
    return None


def _sin_score_response(uid: str, total_events: int, umbral_aprendizaje: int) -> dict:
    return {
        "uid": uid,
        "risk_score_hibrido": None,
        "nivel_sugerido": None,
        "cobertura": COBERTURA_SIN_SCORE,
        "accion_sugerida": ACCION_FUERA_DE_ALCANCE,
        # Uid de tipo ipaddress/volumen de cuenta de servicio: el concepto de
        # aprendizaje personal no aplica, se completa el campo igual para no
        # dejar un hueco en EventoScoreOut.
        "en_aprendizaje": False,
        "total_events": total_events,
        "umbral_aprendizaje": umbral_aprendizaje,
    }


def process_event(uid: str, event: dict, artifacts: Artifacts) -> dict:
    """Delega la lectura/mutación/escritura del estado a `update_state()`
    (WATCH/MULTI/EXEC + reintento en redis_state.py) para que dos eventos
    del mismo uid en paralelo no se pisen: `_mutate` recalcula desde cero en
    cada reintento, así que debe ser puro respecto a I/O externo (no hace
    falta más que leer `artifacts`/`event`, ya inmutables acá)."""
    _inicio = time.perf_counter()
    event_time = parse_event_time(event)
    event_date = event_time.date().isoformat()
    uid_type = event["uidType"]
    country = location_country(event)
    feature_set = feature_set_de(artifacts.config)
    iso_cols, lstm_cols = columnas(feature_set)
    tz = zona_horaria() if feature_set == "v2" else None
    # 3b: (uid, tipo) declarado como cuenta de servicio -> fuera del agregado diario del IF (lectura de config fuera de _mutate)
    declarado = event["type"] in tipos_declarados(uid)

    response: dict = {}
    closed_day: dict = {}
    drift_findings: list = []
    novedad_cerrada: list = []  # (fecha, recursos nuevos) a registrar fuera de _mutate (SCORING_DETECTOR_NOVEDAD=nivel)

    def _mutate(state: UserScoringState) -> UserScoringState:
        closed_day.clear()
        drift_findings.clear()
        novedad_cerrada.clear()
        state.total_events += 1
        state.last_event_epoch = time.time()
        umbral_aprendizaje = get_umbral_aprendizaje()

        if uid_type == "ipaddress" or state.total_events > SERVICE_ACCOUNT_VOLUME_THRESHOLD:
            response.clear()
            response.update(_sin_score_response(uid, state.total_events, umbral_aprendizaje))
            return state

        # 1.1: un evento backdated (timestamp anterior al dia que iso_day.date
        # viene acumulando -- agente reenviando cola tras un blip de red,
        # correccion de reloj, reordenamiento entre captura y POST /eventos)
        # nunca debe entrar al branch de cierre de abajo: cerraria el dia en
        # curso con un score parcial y resetearia iso_day hacia atras,
        # corrompiendo hybrid_anchor en silencio.
        # event_date == iso_day.date (mismo dia, sigue acumulando normal) ya
        # cae fuera de ambas ramas de este if/elif sin necesidad de un guard
        # aparte.
        is_backdated = state.iso_day.date is not None and event_date < state.iso_day.date
        # 3b: sin eventos no declarados hoy, el dia no existe para el IF: puntuacion provisional, sin tocar el estado del dia
        solo_declarado = declarado and not is_backdated and state.iso_day.date != event_date

        if is_backdated:
            logger.warning(
                "Evento backdated descartado del agregado diario IsoForest "
                "(uid=%s, event_date=%s, iso_day.date=%s)",
                uid, event_date, state.iso_day.date,
            )
        elif (not declarado and state.iso_day.date is not None and state.iso_day.date != event_date
              and state.last_day_score is not None):
            closing_date = state.iso_day.date
            state.hybrid_anchor = _fold_in_closed_day(
                state.hybrid_anchor, closing_date, state.last_day_score, artifacts.config["vida_media_dias"]
            )
            closed_day.update({
                "uid": uid,
                "fecha": closing_date,
                "risk_score_hibrido": (max(state.hybrid_anchor.score, state.last_day_score)
                                       if calibracion_service.decay_sin_diluir() else state.hybrid_anchor.score),
                "nivel_sugerido": state.last_nivel_sugerido,
                "cobertura": state.last_cobertura,
                "accion_sugerida": state.last_accion_sugerida,
                "explicacion": state.last_explicacion,
                "motivo": state.last_motivo,
            })

        last_time = None if state.continuity.last_time is None else datetime.fromisoformat(state.continuity.last_time)

        lstm_features = compute_lstm_event_features(
            event_time, event["type"], country,
            last_time, state.continuity.last_country, state.continuity.last_type,
            artifacts.type_encoding, feature_set,
        )
        # Sin LSTM: con `markov` el componente de secuencia es el perfil Markov (markov_service.py); con `iso`, el default,
        # no hay componente de secuencia. Con `lstm`, artifacts.markov y nudos_iso son None y todo sigue igual que v1.
        markov_on = artifacts.markov is not None
        iso_solo = artifacts.nudos_iso is not None
        if not markov_on and not iso_solo:
            state.lstm, _chunk_result = update_lstm_buffer(state.lstm, lstm_features, artifacts)
        state.continuity = ContinuityState(last_time=event_time.isoformat(), last_country=country, last_type=event["type"])

        # is_backdated: update_daily_aggregate tambien resetea el acumulado
        # cuando event_date != state.iso_day.date (mismo mecanismo interno
        # que el branch de cierre) -- descartar el resultado en vez de
        # asignarlo es lo que efectivamente mantiene iso_day sin tocar. El
        # feature_dict resultante (acumulador arrancado fresco en event_date)
        # sigue siendo valido para scorear ESTE evento en tiempo real.
        if is_backdated or solo_declarado:
            _, feature_dict = update_daily_aggregate(state.iso_day, event, event_date, feature_set, tz)
        elif declarado:
            feature_dict = feature_dict_desde(state.iso_day, feature_set)
        else:
            state.iso_day, feature_dict = update_daily_aggregate(state.iso_day, event, event_date, feature_set, tz)
        if not is_backdated:
            state.linea_base = score_common.linea_base_sumar(
                state.linea_base, event["type"], event_date,
                linea_base_service.parametros(artifacts.config)["ventana_dias"])
        iso_result = score_isoforest(feature_dict, artifacts)
        explicacion = explicar_features(feature_dict, artifacts)

        coverage = determine_coverage(uid_type, state.total_events, state.lstm.chunks_completed)
        # compute_lstm_user_risk ya devuelve is_anomaly_lstm_user=False cuando
        # chunks_completed==0 -- exactamente la condicion bajo la cual coverage
        # da 'parcial' (coverage.py). Llamarlo aca, incondicional, adelanta el
        # calculo sin cambiar el valor que antes solo se resolvia dentro de la
        # rama COBERTURA_COMPLETA de abajo.
        mk = None
        if markov_on:
            state.markov, mk = markov_service.actualizar(
                state.markov, event["type"], event_time, artifacts.markov, zona_horaria())
            coverage = COBERTURA_COMPLETA if mk.risk_markov is not None else COBERTURA_PARCIAL
            # el anomalo de "secuencia" que ven el congelamiento del baseline y la regla de piso pasa a ser el Markov
            lstm_risk = LstmUserRisk(lstm_risk_user=None, is_anomaly_lstm_user=mk.is_anomaly)
            # Solo ISO congela el perfil Markov: congelar tambien por la anomalia del propio Markov se realimenta
            # (lo nuevo nunca entra al perfil y los dias siguientes salen mas anomalos): FPR >= alto 11,3 % contra
            # 4,5 % en dias reales DEV.
            if iso_result.is_anomaly:
                markov_service.congelar(state.markov)
        elif iso_solo:
            iso_dias, con_historia = markov_service.historia_iso(state.iso_dias, event_date)
            if not solo_declarado:
                state.iso_dias = iso_dias
            coverage = COBERTURA_COMPLETA if con_historia else COBERTURA_PARCIAL
            lstm_risk = LstmUserRisk(lstm_risk_user=None, is_anomaly_lstm_user=False)
        else:
            lstm_risk = compute_lstm_user_risk(state.lstm, artifacts)

        lstm_feature_dict = None
        if lstm_features.type_encoded is not None:
            lstm_feature_dict = dict(zip(lstm_cols, lstm_features.as_vector(feature_set)))

        # --- Fase 2a, blend con el baseline personal: calculado ANTES de que
        # update_personal_baseline mute state.personal_baseline mas abajo,
        # para no incluir el evento actual en su propia referencia. No toca
        # iso_result.is_anomaly ni lstm_risk.is_anomaly_lstm_user (esos ya
        # quedaron resueltos arriba, contra el modelo poblacional puro) --
        # regla_piso (assign_nivel_con_piso mas abajo) sigue viendo
        # exclusivamente esos dos booleans, sin dependencia del blend.
        w_personal = _peso_personal(state.total_events, umbral_aprendizaje)
        personal_risk_iso = personal_risk_percentile(state.personal_baseline.iso, iso_cols, feature_dict)
        risk_score_iso_ajustado = blend_con_personal(iso_result.risk_score_iso, personal_risk_iso, w_personal)
        personal_risk_lstm = None
        if lstm_feature_dict is not None:
            personal_risk_lstm = personal_risk_percentile(state.personal_baseline.lstm, lstm_cols, lstm_feature_dict)

        # --- Fase 1, baseline personal: side-effect puro sobre
        # state.personal_baseline, se congela si el evento es anomalo segun
        # cualquiera de los dos modelos.
        state.personal_baseline = update_personal_baseline(
            state.personal_baseline, feature_dict, lstm_feature_dict,
            iso_result.is_anomaly, lstm_risk.is_anomaly_lstm_user, iso_cols, lstm_cols,
        )

        # --- Fase 2b, drift alert (ver drift_service.py): rotacion reactiva
        # del ancla, calculada DESPUES de la mutacion de Fase 1 de arriba
        # (lee la media ya actualizada con el evento actual). No participa
        # de risk_score_hibrido_dia/nivel_sugerido/accion_id/regla_piso --
        # solo detecta y deja un finding para persistir afuera de _mutate
        # (mismo patron que closed_day/write_closed_day: el side-effect real
        # a Postgres queda fuera de este closure, que puede reintentarse).
        state.personal_baseline, findings = check_and_rotate_anchor(state.personal_baseline, event_date, iso_cols, lstm_cols)
        drift_findings.extend(findings)

        if iso_solo:
            risk_score_hibrido_dia = (float(score_common.markov_calibrar(risk_score_iso_ajustado, artifacts.nudos_iso))
                                      if con_historia or calibracion_service.calibracion_siempre() else risk_score_iso_ajustado)
            is_anomaly_lstm_user = False
        elif markov_on and mk.risk_markov is not None:
            # max de percentiles calibrado: OR de ISO y Markov con un solo umbral
            risk_score_hibrido_dia = float(score_common.markov_calibrar(
                max(risk_score_iso_ajustado, mk.risk_markov), artifacts.markov.nudos))
            is_anomaly_lstm_user = mk.is_anomaly
        elif markov_on:
            # sin perfil Markov todavia (< 3 dias): ISO solo, igual que la cobertura parcial de v1
            risk_score_hibrido_dia = risk_score_iso_ajustado
            is_anomaly_lstm_user = False
        elif coverage == COBERTURA_COMPLETA:
            lstm_risk_ajustado = blend_con_personal(lstm_risk.lstm_risk_user, personal_risk_lstm, w_personal)
            risk_score_hibrido_dia = score_common.combine_weighted_average(
                risk_score_iso_ajustado, lstm_risk_ajustado, artifacts.config["w_iso"]
            )
            is_anomaly_lstm_user = lstm_risk.is_anomaly_lstm_user
        else:
            risk_score_hibrido_dia = risk_score_iso_ajustado
            is_anomaly_lstm_user = False

        if not solo_declarado:
            state.last_day_score = float(risk_score_hibrido_dia)

        provisional_anchor = _fold_in_closed_day(
            state.hybrid_anchor, event_date, float(risk_score_hibrido_dia), artifacts.config["vida_media_dias"]
        )
        risk_score_hibrido = provisional_anchor.score
        if calibracion_service.decay_sin_diluir():
            risk_score_hibrido = max(risk_score_hibrido, float(risk_score_hibrido_dia))

        nov = None
        informativos: list[str] = []
        if novedad_service.detector_novedad():
            # informativo (novedad_service.py): no cambia score, nivel ni accion, salvo el modo "nivel" de abajo
            state.novedad, nov = novedad_service.actualizar(state.novedad, event, event_date)
            if nov.es_nuevo:
                explicacion = explicacion + [FeatureContribucion(
                    feature=f"primer acceso a {nov.recurso}", z_score=float(nov.nuevos_hoy), direccion=DIRECCION_ENCIMA)]
            informativos = novedad_service.informativos(state.novedad, event, event_date)
            # la carpeta vigilada ya salio arriba como "carpeta:<x>": no repetirla (la cola si la sigue recibiendo)
            repetida = ("carpeta_vigilada:" + nov.recurso.split(":", 1)[1]
                        if nov.es_nuevo and nov.recurso.startswith("carpeta:") else None)
            explicacion = explicacion + [
                FeatureContribucion(feature=f"primer acceso a {c} (informativo)", z_score=1.0, direccion=DIRECCION_ENCIMA)
                for c in informativos if c != repetida]
        escala_novedad = False
        if nov is not None and novedad_service.novedad_al_nivel():
            if nov.dia_cerrado is not None:
                novedad_cerrada.append(nov.dia_cerrado)
            if nov.es_nuevo:
                umbral_nov = novedad_service.umbral_nuevos(event_date)
                escala_novedad = umbral_nov is not None and nov.valor > umbral_nov  # empate no alerta (11c_)

        umbrales = get_umbrales(artifacts)
        nivel_sugerido = score_common.assign_nivel_con_piso(
            risk_score_hibrido, iso_result.is_anomaly or escala_novedad, is_anomaly_lstm_user and markov_service.piso_markov(),
            thresholds=umbrales, nivel_piso=artifacts.config["regla_piso"]["nivel_minimo"],
        )
        # D1: antes de la regla de ubicacion, que conserva su piso (los backdated no suman a la linea base de hoy)
        motivo_lb = None
        if linea_base_service.puerta_activa() and not is_backdated:
            motivo_lb = score_common.linea_base_motivo(state.linea_base, linea_base_service.parametros(artifacts.config))
            if score_common.aplicar_puerta_linea_base(nivel_sugerido, motivo_lb) == nivel_sugerido:
                motivo_lb = None  # no cambio el nivel: no se explica
            else:
                nivel_sugerido = "medio"
                explicacion = explicacion + [FeatureContribucion(
                    feature="dentro de su línea base propia", z_score=0.0, direccion=DIRECCION_DEBAJO)]
        # 3d: piso por exposicion de contenido existente hacia un destino externo nuevo (despues de la puerta D1)
        exposicion = None
        if exposicion_service.detector_exposicion() and not is_backdated:
            state.exposicion, exposicion = exposicion_service.actualizar(state.exposicion, event, event_date)
            if exposicion:
                nivel_sugerido = ubicacion_service.aplicar_piso(nivel_sugerido, exposicion_service.NIVEL, umbrales)
                explicacion = explicacion + [FeatureContribucion(
                    feature=f"exposición: {exposicion}", z_score=1.0, direccion=DIRECCION_ENCIMA)]
        pais_nuevo = None
        nivel_pais = ubicacion_service.nivel_pais_nuevo()
        if iso_solo and nivel_pais and not is_backdated:
            state.ubicacion, pais_nuevo = ubicacion_service.actualizar(state.ubicacion, country, event_date, con_historia)
            if pais_nuevo:
                nivel_sugerido = ubicacion_service.aplicar_piso(nivel_sugerido, nivel_pais, umbrales)
                explicacion = explicacion + [FeatureContribucion(
                    feature=f"ubicación nueva: {pais_nuevo}", z_score=1.0, direccion=DIRECCION_ENCIMA)]
        if cola_service.cola_activa() and not is_backdated:
            # solo para la cola: que nivel daria sin la novedad; nivel_sugerido no cambia
            nivel_sin_novedad = score_common.assign_nivel_con_piso(
                risk_score_hibrido, iso_result.is_anomaly, is_anomaly_lstm_user and markov_service.piso_markov(),
                thresholds=umbrales, nivel_piso=artifacts.config["regla_piso"]["nivel_minimo"],
            )
            state.cola = cola_service.actualizar(
                state.cola, cola_service.clases(nivel_sin_novedad, nov.recurso if escala_novedad else None, informativos),
                event_date)
        accion_sugerida = ACCION_SUGERIDA.get(nivel_sugerido, "Sin descripcion configurada para este nivel.")
        en_aprendizaje = state.en_aprendizaje(umbral_aprendizaje)
        atenuada = accion_atenuada(en_aprendizaje, event["type"])
        accion_id = ACCION_USUARIO_NUEVO if atenuada else _accion_para_nivel(nivel_sugerido)
        senales = senales_critico(pais_nuevo, exposicion, risk_score_hibrido)
        una_senal = critico_dos_senales() and not atenuada and nivel_sugerido == "critico" and len(senales) < 2
        if una_senal:
            accion_id = _accion_para_nivel("alto")

        # XAI: campos adicionales de solo lectura, sin efecto en el calculo
        # de nivel_sugerido/accion_id de arriba.
        w_iso_ef = w_iso_efectivo(coverage, artifacts)
        piso_aplicado = regla_piso_aplicada(risk_score_hibrido, nivel_sugerido, umbrales)
        n_personal = personal_baseline_n(state.personal_baseline)
        motivo = construir_motivo(piso_aplicado, w_iso_ef, atenuada, tercer_modelo=markov_on, iso_solo=iso_solo,
                                  con_historia=coverage == COBERTURA_COMPLETA)
        if escala_novedad:
            motivo += f" Nivel elevado por primer acceso a {nov.recurso} (novedad sobre el cuantil movil)."
        if motivo_lb:
            motivo += f" Nivel bajado a medio: {motivo_lb}."
        if declarado:
            motivo += " Evento de cuenta de servicio declarada: fuera del agregado diario del IF."
        if exposicion:
            motivo += (f" Nivel minimo {exposicion_service.NIVEL} por exposicion de contenido existente hacia un destino "
                       f"externo nuevo: {exposicion}.")
        if pais_nuevo:
            motivo += f" Nivel minimo {nivel_pais} por ubicacion nueva ({pais_nuevo}), regla de ubicacion."
        if una_senal:
            motivo += f" Accion de alto: critico con una sola senal ({', '.join(senales) or 'ninguna'})."
        if mk is not None:
            explicacion = explicacion + [
                FeatureContribucion(feature=f"secuencia: {txt}", z_score=valor, direccion=DIRECCION_ENCIMA)
                for txt, valor in mk.explicacion]

        state.last_risk_score_hibrido = risk_score_hibrido
        state.last_nivel_sugerido = nivel_sugerido
        state.last_cobertura = coverage
        state.last_accion_sugerida = accion_sugerida
        state.last_accion_id = accion_id
        state.last_explicacion = [asdict(contribucion) for contribucion in explicacion]
        state.last_motivo = motivo

        response.clear()
        response.update({
            "uid": uid,
            "risk_score_hibrido": risk_score_hibrido,
            "nivel_sugerido": nivel_sugerido,
            "cobertura": coverage,
            "accion_sugerida": accion_sugerida,
            "accion_id": accion_id,
            "explicacion": [asdict(contribucion) for contribucion in explicacion],
            "en_aprendizaje": en_aprendizaje,
            "total_events": state.total_events,
            "umbral_aprendizaje": umbral_aprendizaje,
            "w_iso_efectivo": w_iso_ef,
            "regla_piso_aplicada": piso_aplicado,
            "personal_baseline_n": n_personal,
            "motivo": motivo,
        })
        return state

    update_state(uid, _mutate)
    try:
        push_recent_event(uid, {
            "timestamp": event_time.isoformat(),
            "tipo": event["type"],
            "risk_score_hibrido": response.get("risk_score_hibrido"),
            "nivel_sugerido": response.get("nivel_sugerido"),
            "accion_id": response.get("accion_id"),
            "detalle": _derivar_detalle(event),
            # HU-05 c2: None si es sin_score (no trae la clave) o viene vacia.
            "explicacion": response.get("explicacion") or None,
        })
    except Exception:
        logger.exception("No se pudo actualizar eventos recientes uid=%r", uid)
    registrar_evento_crudo(uid, event_time, event["type"], event)
    if closed_day:
        write_closed_day(**closed_day)
        if umbral_movil_service.umbral_movil_activo():
            try:
                umbral_movil_service.registrar_dia(closed_day["fecha"], closed_day["risk_score_hibrido"])
            except Exception:
                logger.exception("No se pudo registrar el dia para el umbral movil uid=%r", uid)
    for fecha_nov, n_nov in novedad_cerrada:
        try:
            novedad_service.registrar_nuevos(fecha_nov, n_nov)
        except Exception:
            logger.exception("No se pudo registrar la novedad de destino del dia uid=%r", uid)
    if drift_findings:
        write_drift_alerts(uid, event_date, drift_findings)
    # Desde aca el estado ya esta guardado: una excepcion daria 500 sin cachear el dedup y el reintento del agente
    # contaria el evento dos veces. Todo lo que sigue es best-effort.
    try:
        if get_notif_niveles().get(response.get("nivel_sugerido"), False):
            notificar_admin_si_corresponde(
                uid,
                response.get("nivel_sugerido"),
                response.get("risk_score_hibrido"),
                explicacion=response.get("explicacion"),
                timestamp=event_time.isoformat(),
                accion_id=response.get("accion_id"),
            )
    except Exception:
        logger.exception("No se pudo evaluar la notificacion uid=%r", uid)

    # Eje 3 (b): enriquecimiento de contexto via mock IAM -- nunca dentro de
    # _mutate (llamada HTTP, no puede vivir en el closure de reintento
    # WATCH/MULTI/EXEC). Se ejecuta siempre, exito o fallo, para no dejar
    # state.last_role/last_department con un valor viejo indefinidamente.
    role, department = None, None
    try:
        role, department = resolver_rol_departamento(uid)
    except Exception:
        logger.exception("No se pudo resolver rol/departamento IAM uid=%r", uid)

    # UEBA -> IAM: solo en transicion de nivel (no por evento). Si falla,
    # last_iam_nivel no avanza y se reintenta en el proximo evento.
    nivel = response.get("nivel_sugerido")
    nivel_iam = None
    try:
        nivel_iam = load_state(uid).last_iam_nivel
        if nivel is not None and nivel != nivel_iam and sincronizar_riesgo_iam(uid, nivel):
            nivel_iam = nivel
    except Exception:
        logger.exception("No se pudo sincronizar riesgo con IAM uid=%r", uid)

    def _mutate_iam(state: UserScoringState) -> UserScoringState:
        state.last_role = role
        state.last_department = department
        state.last_iam_nivel = nivel_iam
        return state

    try:
        update_state(uid, _mutate_iam)
    except Exception:
        logger.exception("No se pudo guardar rol/departamento IAM uid=%r", uid)
    response["role"] = role
    response["department"] = department

    _registrar_latencia_scoring((time.perf_counter() - _inicio) * 1000)
    return response
