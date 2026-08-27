import type { Nivel } from '../types'
import { useNivelOrden } from '../hooks/useNivelOrden'
import { nivelLabel, nivelStyle } from '../lib/nivelDisplay'

function RiskBadge({ nivel }: { nivel: Nivel }) {
  const nivelOrden = useNivelOrden()
  const { className: style, Icon } = nivelStyle(nivel, nivelOrden)
  const label = nivelLabel(nivel)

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
