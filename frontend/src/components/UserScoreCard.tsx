import RiskBadge from './RiskBadge'
import CoverageBadge from './CoverageBadge'
import LearningProgressBadge from './LearningProgressBadge'
import Card from './Card'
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
}

const DIRECCION_TEXTO: Record<FeatureContribucion['direccion'], string> = {
  por_encima: 'por encima',
  por_debajo: 'por debajo',
}

function describirContribucion({ feature, z_score, direccion }: FeatureContribucion) {
  return `${feature} ${DIRECCION_TEXTO[direccion]} de lo habitual (z=${z_score})`
}

const SCORE_COLOR: Record<string, string> = {
  bajo: 'text-risk-low-text',
  medio: 'text-risk-medium-text',
  alto: 'text-risk-high-text',
  critico: 'text-risk-critical-text',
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
}: UserScoreCardProps) {
  const scoreColor = nivel ? SCORE_COLOR[nivel] : 'text-text'

  return (
    <Card>
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <h2 className="font-mono text-sm text-text">{uid}</h2>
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
      {explicacion && explicacion.length > 0 && (
        <p className="mt-2 text-xs text-text-muted">
          Por qué: {explicacion.map(describirContribucion).join('; ')}
        </p>
      )}
    </Card>
  )
}

export default UserScoreCard
