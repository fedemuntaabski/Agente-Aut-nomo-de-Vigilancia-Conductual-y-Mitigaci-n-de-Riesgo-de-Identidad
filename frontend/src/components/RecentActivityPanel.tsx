import { Siren } from 'lucide-react'
import { useDemoEvents } from '../hooks/useDemoEvents'
import { useNivelOrden } from '../hooks/useNivelOrden'
import { nivelStyle, nivelTextClassName } from '../lib/nivelDisplay'
import { DEMO_ACTIVITY_PANEL_ENABLED } from '../lib/demoNotifications'
import { cuerpoEvento } from '../lib/riskDiff'

function hora(ts: number): string {
  return new Date(ts).toLocaleTimeString('es-AR', { hour12: false })
}

/**
 * Actividad reciente detectada por el polling, más nuevo primero. Solo refleja
 * lo que ya ocurrió en pantalla — no consulta nada a la API.
 *
 * Se oculta solo mientras no haya eventos, así que no ocupa espacio hasta que
 * pasa algo. Para apagarlo: DEMO_ACTIVITY_PANEL_ENABLED = false en
 * src/lib/demoNotifications.ts
 */
function RecentActivityPanel() {
  const { recentEvents } = useDemoEvents()
  const nivelOrden = useNivelOrden()

  if (!DEMO_ACTIVITY_PANEL_ENABLED) return null
  if (recentEvents.length === 0) return null

  return (
    <section className="mb-4 rounded-md border border-border bg-surface">
      <h2 className="border-b border-border px-3 py-2 text-xs font-medium text-text-secondary">
        Actividad reciente{' '}
        <span className="font-mono text-text-muted">({recentEvents.length})</span>
      </h2>
      <ul className="divide-y divide-border">
        {recentEvents.map((e, i) => {
          const { Icon: IconoNivel } = nivelStyle(e.nivel, nivelOrden)
          const Icono = e.enforcement ? Siren : (IconoNivel ?? Siren)
          const color = e.enforcement ? 'text-risk-critical-text' : nivelTextClassName(e.nivel, nivelOrden)
          return (
            <li
              key={`${e.ts}-${e.uid}-${i}`}
              className="flex items-center gap-2 px-3 py-1.5 text-xs"
            >
              <Icono className={`h-3.5 w-3.5 shrink-0 ${color}`} />
              <span className="shrink-0 font-mono text-text-muted">{hora(e.ts)}</span>
              <span className="truncate font-mono text-text">{e.uid}</span>
              <span className="truncate text-text-secondary">{cuerpoEvento(e)}</span>
            </li>
          )
        })}
      </ul>
    </section>
  )
}

export default RecentActivityPanel
