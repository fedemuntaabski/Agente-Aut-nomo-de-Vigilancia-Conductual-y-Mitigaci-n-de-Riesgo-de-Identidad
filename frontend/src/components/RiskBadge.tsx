import { AlertOctagon, AlertTriangle, ShieldAlert, ShieldCheck } from 'lucide-react'
import type { ComponentType } from 'react'
import type { Nivel } from '../types'

const STYLES: Record<string, string> = {
  bajo: 'bg-risk-low-bg text-risk-low-text border-risk-low-border',
  medio: 'bg-risk-medium-bg text-risk-medium-text border-risk-medium-border',
  alto: 'bg-risk-high-bg text-risk-high-text border-risk-high-border',
  critico:
    'bg-risk-critical-bg text-risk-critical-text border-risk-critical-border font-semibold ring-1 ring-risk-critical-border/50',
}

const LABELS: Record<string, string> = {
  bajo: 'Bajo',
  medio: 'Medio',
  alto: 'Alto',
  critico: 'Crítico',
}

const ICONS: Record<string, ComponentType<{ className?: string }>> = {
  bajo: ShieldCheck,
  medio: ShieldAlert,
  alto: AlertTriangle,
  critico: AlertOctagon,
}

function RiskBadge({ nivel }: { nivel: Nivel }) {
  const style = nivel ? STYLES[nivel] : 'bg-surface-hover text-text-muted border-border'
  const label = nivel ? LABELS[nivel] : 'Sin datos'
  const Icon = nivel ? ICONS[nivel] : null

  return (
    <span
      className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-1 text-xs font-medium ${style}`}
    >
      {Icon && <Icon className="h-3.5 w-3.5" />}
      {label}
    </span>
  )
}

export default RiskBadge
