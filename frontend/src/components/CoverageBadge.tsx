import type { Cobertura } from '../types'

const STYLES: Record<Cobertura, string> = {
  completa: 'bg-blue-100 text-blue-800',
  parcial: 'bg-slate-200 text-slate-700',
  sin_score: 'bg-slate-100 text-slate-400',
}

const LABELS: Record<Cobertura, string> = {
  completa: 'Completa',
  parcial: 'Parcial',
  sin_score: 'Sin score',
}

function CoverageBadge({ cobertura }: { cobertura: Cobertura }) {
  return (
    <span className={`rounded-full px-2 py-1 text-xs font-medium ${STYLES[cobertura]}`}>
      {LABELS[cobertura]}
    </span>
  )
}

export default CoverageBadge
