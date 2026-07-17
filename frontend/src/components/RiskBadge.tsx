import type { Nivel } from '../types'

const STYLES: Record<string, string> = {
  bajo: 'bg-green-100 text-green-800',
  medio: 'bg-yellow-100 text-yellow-800',
  alto: 'bg-orange-100 text-orange-800',
  critico: 'bg-red-100 text-red-800',
}

const LABELS: Record<string, string> = {
  bajo: 'Bajo',
  medio: 'Medio',
  alto: 'Alto',
  critico: 'Crítico',
}

function RiskBadge({ nivel }: { nivel: Nivel }) {
  const style = nivel ? STYLES[nivel] : 'bg-slate-100 text-slate-500'
  const label = nivel ? LABELS[nivel] : 'Sin datos'
  return <span className={`rounded-full px-2 py-1 text-xs font-medium ${style}`}>{label}</span>
}

export default RiskBadge
