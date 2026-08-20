import { GraduationCap } from 'lucide-react'

type LearningProgressBadgeProps = {
  enAprendizaje: boolean
  totalEvents: number
  umbral: number
}

function LearningProgressBadge({ enAprendizaje, totalEvents, umbral }: LearningProgressBadgeProps) {
  if (!enAprendizaje) return null

  const pct = Math.min(100, Math.round((totalEvents / umbral) * 100))

  return (
    <span className="inline-flex items-center gap-1.5 rounded-full border border-learning-border bg-learning-bg px-2.5 py-1 text-xs font-medium text-learning-text">
      <GraduationCap className="h-3.5 w-3.5" />
      En aprendizaje ({totalEvents}/{umbral})
      <span className="ml-1 h-1.5 w-10 overflow-hidden rounded-full bg-learning-border/40">
        <span className="block h-full bg-learning-text" style={{ width: `${pct}%` }} />
      </span>
    </span>
  )
}

export default LearningProgressBadge
