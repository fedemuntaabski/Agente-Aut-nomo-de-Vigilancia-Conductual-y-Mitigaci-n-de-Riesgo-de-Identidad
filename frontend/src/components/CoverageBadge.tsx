import type { Cobertura } from '../types'

const STYLES: Record<Cobertura, string> = {
  completa: 'bg-coverage-full-bg text-coverage-full-text border-coverage-full-border',
  parcial: 'bg-coverage-partial-bg text-coverage-partial-text border-coverage-partial-border',
  sin_score: 'bg-coverage-none-bg text-coverage-none-text border-coverage-none-border',
}

const LABELS: Record<Cobertura, string> = {
  completa: 'Completa',
  parcial: 'Parcial',
  sin_score: 'Sin score',
}

function CoverageBadge({ cobertura }: { cobertura: Cobertura }) {
  return (
    <span
      className={`inline-flex items-center rounded-full border px-2.5 py-1 text-xs font-medium ${STYLES[cobertura]}`}
    >
      {LABELS[cobertura]}
    </span>
  )
}

export default CoverageBadge
