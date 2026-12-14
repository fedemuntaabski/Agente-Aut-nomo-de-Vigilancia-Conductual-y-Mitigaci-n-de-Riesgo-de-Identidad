import RiskBadge from './RiskBadge'
import CoverageBadge from './CoverageBadge'
import LearningProgressBadge from './LearningProgressBadge'
import Card from './Card'
import { useNivelOrden } from '../hooks/useNivelOrden'
import { formatScore, nivelLabel, nivelStyle, nivelTextClassName } from '../lib/nivelDisplay'
import { KeyRound } from 'lucide-react'
import { DIRECCION_TEXTO, esNovedad, featureFrase, featureLabel, minusculaInicial } from '../lib/featureLabels'
import { formatFechaHora } from '../lib/formatFecha'
import type { EventoScoreOut, FeatureContribucion } from '../types'

type UserScoreCardProps = {
  uid: string
  riskScore: EventoScoreOut['risk_score_hibrido']
  nivel: EventoScoreOut['nivel_sugerido']
  cobertura: EventoScoreOut['cobertura']
  accionSugerida: string
  explicacion?: EventoScoreOut['explicacion']
  enAprendizaje: EventoScoreOut['en_aprendizaje']
  totalEvents: EventoScoreOut['total_events']
  umbralAprendizaje: EventoScoreOut['umbral_aprendizaje']
  motivo?: EventoScoreOut['motivo']
  role?: EventoScoreOut['role']
  department?: EventoScoreOut['department']
  iamNivel?: EventoScoreOut['iam_nivel']
  iamSesionesRevocadas?: EventoScoreOut['iam_sesiones_revocadas']
  confirmacion?: {
    accionId?: EventoScoreOut['last_confirmacion_accion_id']
    estado?: EventoScoreOut['last_confirmacion_estado']
    timestamp?: EventoScoreOut['last_confirmacion_timestamp']
    detalle?: EventoScoreOut['last_confirmacion_detalle']
  }
}

function describirContribucion(c: FeatureContribucion) {
  if (esNovedad(c.feature)) return minusculaInicial(featureFrase(c))
  return `${featureLabel(c.feature)} ${DIRECCION_TEXTO[c.direccion]}`
}

function UserScoreCard({
  uid,
  riskScore,
  nivel,
  cobertura,
  accionSugerida,
  explicacion,
  enAprendizaje,
  totalEvents,
  umbralAprendizaje,
  motivo,
  role,
  department,
  iamNivel,
  iamSesionesRevocadas,
  confirmacion,
}: UserScoreCardProps) {
  const nivelOrden = useNivelOrden()
  const scoreColor = nivelTextClassName(nivel, nivelOrden)

  return (
    <Card>
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="font-mono text-sm text-text">{uid}</h2>
          {(role || department) && (
            <p className="text-xs text-text-muted">
              {[role, department].filter(Boolean).join(' · ')}
            </p>
          )}
        </div>
        <div className="flex flex-wrap gap-2">
          <RiskBadge nivel={nivel} />
          <CoverageBadge cobertura={cobertura} />
          <LearningProgressBadge enAprendizaje={enAprendizaje} totalEvents={totalEvents} umbral={umbralAprendizaje} />
          {iamNivel && (
            <span
              title="Último nivel de riesgo que la API escribió en el IAM (Keycloak)"
              className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-1 text-xs font-medium ${nivelStyle(iamNivel, nivelOrden).className}`}
            >
              <KeyRound className="h-3.5 w-3.5" />
              IAM: {nivelLabel(iamNivel)}
              {iamSesionesRevocadas ? ' · sesiones cerradas' : ''}
            </span>
          )}
        </div>
      </div>
      <span className="text-xs font-medium uppercase tracking-wide text-text-muted">
        Risk score
      </span>
      <p className={`font-mono text-4xl font-semibold sm:text-5xl ${scoreColor}`}>
        {riskScore !== null ? formatScore(riskScore) : '—'}
      </p>
      <p className="mt-2 text-sm text-text-secondary">{accionSugerida}</p>
      {(motivo || (explicacion && explicacion.length > 0)) && (
        <p className="mt-2 text-xs text-text-muted">
          Por qué:{' '}
          {[
            motivo,
            explicacion && explicacion.length > 0 ? explicacion.map(describirContribucion).join('; ') : null,
          ]
            .filter(Boolean)
            .join(' ')}
        </p>
      )}
      <p className="mt-2 text-xs text-text-muted">
        Última acción confirmada:{' '}
        {confirmacion?.accionId
          ? `${confirmacion.accionId} — ${confirmacion.estado ?? '—'}${
              confirmacion.timestamp ? ` (${formatFechaHora(confirmacion.timestamp)})` : ''
            }`
          : '—'}
      </p>
      {confirmacion?.detalle?.map((linea, i) => (
        <p key={i} className="break-all font-mono text-xs text-text-muted">
          {linea}
        </p>
      ))}
    </Card>
  )
}

export default UserScoreCard
