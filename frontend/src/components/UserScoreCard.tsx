import RiskBadge from './RiskBadge'
import CoverageBadge from './CoverageBadge'
import LearningProgressBadge from './LearningProgressBadge'
import Card from './Card'
import { useNivelOrden } from '../hooks/useNivelOrden'
import { nivelTextClassName } from '../lib/nivelDisplay'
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
  confirmacion?: {
    accionId?: EventoScoreOut['last_confirmacion_accion_id']
    estado?: EventoScoreOut['last_confirmacion_estado']
    timestamp?: EventoScoreOut['last_confirmacion_timestamp']
    detalle?: EventoScoreOut['last_confirmacion_detalle']
  }
}

const DIRECCION_TEXTO: Record<FeatureContribucion['direccion'], string> = {
  por_encima: 'por encima',
  por_debajo: 'por debajo',
}

function describirContribucion({ feature, z_score, direccion }: FeatureContribucion) {
  return `${feature} ${DIRECCION_TEXTO[direccion]} de lo habitual (z=${z_score})`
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
        </div>
      </div>
      <span className="text-xs font-medium uppercase tracking-wide text-text-muted">
        Risk score
      </span>
      <p className={`font-mono text-4xl font-semibold sm:text-5xl ${scoreColor}`}>
        {riskScore !== null ? riskScore.toFixed(2) : '—'}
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
              confirmacion.timestamp ? ` (${new Date(confirmacion.timestamp).toLocaleString()})` : ''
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
