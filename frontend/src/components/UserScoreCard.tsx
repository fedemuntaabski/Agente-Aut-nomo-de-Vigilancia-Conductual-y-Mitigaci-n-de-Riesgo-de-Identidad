import RiskBadge from './RiskBadge'
import CoverageBadge from './CoverageBadge'
import type { EventoScoreOut } from '../types'

type UserScoreCardProps = {
  uid: string
  riskScore: EventoScoreOut['risk_score_hibrido']
  nivel: EventoScoreOut['nivel_sugerido']
  cobertura: EventoScoreOut['cobertura']
  accionSugerida: string
}

const SCORE_COLOR: Record<string, string> = {
  bajo: 'text-risk-low-text',
  medio: 'text-risk-medium-text',
  alto: 'text-risk-high-text',
  critico: 'text-risk-critical-text',
}

function UserScoreCard({ uid, riskScore, nivel, cobertura, accionSugerida }: UserScoreCardProps) {
  const scoreColor = nivel ? SCORE_COLOR[nivel] : 'text-text'

  return (
    <div className="rounded-md border border-border bg-surface p-4">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <h2 className="font-mono text-sm text-text">{uid}</h2>
        <div className="flex gap-2">
          <RiskBadge nivel={nivel} />
          <CoverageBadge cobertura={cobertura} />
        </div>
      </div>
      <p className={`font-mono text-4xl font-semibold ${scoreColor}`}>
        {riskScore !== null ? riskScore.toFixed(2) : '—'}
      </p>
      <p className="mt-2 text-sm text-text-secondary">{accionSugerida}</p>
    </div>
  )
}

export default UserScoreCard
