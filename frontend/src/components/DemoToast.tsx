import { AlertOctagon, AlertTriangle, ShieldAlert, ShieldCheck, Siren } from 'lucide-react'
import type { ComponentType } from 'react'
import { cuerpoEvento, tituloEvento } from '../lib/riskDiff'
import type { DemoEvent } from '../lib/riskDiff'

// Sonner se estiliza a mano (el proyecto no usa shadcn/ui): las clases apuntan a
// los tokens de index.css, así que el toast sigue el tema dark/light solo.
const ESTILOS: Record<string, string> = {
  bajo: 'bg-risk-low-bg text-risk-low-text border-risk-low-border',
  medio: 'bg-risk-medium-bg text-risk-medium-text border-risk-medium-border',
  alto: 'bg-risk-high-bg text-risk-high-text border-risk-high-border',
  critico: 'bg-risk-critical-bg text-risk-critical-text border-risk-critical-border',
}

const ICONOS: Record<string, ComponentType<{ className?: string }>> = {
  bajo: ShieldCheck,
  medio: ShieldAlert,
  alto: AlertTriangle,
  critico: AlertOctagon,
}

function DemoToast({ evento }: { evento: DemoEvent }) {
  const nivel = evento.nivel ?? 'bajo'
  const estilo = evento.enforcement
    ? 'bg-risk-critical-bg text-risk-critical-text border-risk-critical-border ring-1 ring-risk-critical-border'
    : (ESTILOS[nivel] ?? 'bg-surface text-text border-border')
  const Icono = evento.enforcement ? Siren : (ICONOS[nivel] ?? ShieldAlert)

  return (
    <div
      role="status"
      className={`flex w-[22rem] max-w-[90vw] items-start gap-2 rounded-md border px-3 py-2 shadow-lg backdrop-blur-sm ${estilo}`}
    >
      <Icono className="mt-0.5 h-4 w-4 shrink-0" />
      <div className="min-w-0">
        <p className={`truncate text-sm ${evento.enforcement ? 'font-semibold' : 'font-medium'}`}>
          {tituloEvento(evento)}
        </p>
        <p className="mt-0.5 font-mono text-xs opacity-80">{cuerpoEvento(evento)}</p>
      </div>
    </div>
  )
}

export default DemoToast
