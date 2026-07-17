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

function UserScoreCard({ uid, riskScore, nivel, cobertura, accionSugerida }: UserScoreCardProps) {
  return (
    <div className="rounded-md border border-slate-200 p-4">
      <div className="mb-3 flex items-center justify-between">
        <h2 className="font-mono text-sm text-slate-900">{uid}</h2>
        <div className="flex gap-2">
          <RiskBadge nivel={nivel} />
          <CoverageBadge cobertura={cobertura} />
        </div>
      </div>
      <p className="text-3xl font-semibold text-slate-900">
        {riskScore !== null ? riskScore.toFixed(2) : '—'}
      </p>
      <p className="mt-2 text-sm text-slate-600">{accionSugerida}</p>
    </div>
  )
}

export default UserScoreCard
