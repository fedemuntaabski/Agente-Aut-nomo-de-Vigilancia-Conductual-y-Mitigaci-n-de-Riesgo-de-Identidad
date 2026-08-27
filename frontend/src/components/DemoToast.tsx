import { Siren } from 'lucide-react'
import { cuerpoEvento, tituloEvento } from '../lib/riskDiff'
import type { DemoEvent } from '../lib/riskDiff'
import { useNivelOrden } from '../hooks/useNivelOrden'
import { nivelStyle } from '../lib/nivelDisplay'

// Sonner se estiliza a mano (el proyecto no usa shadcn/ui): las clases apuntan a
// los tokens de index.css, así que el toast sigue el tema dark/light solo.

function DemoToast({ evento }: { evento: DemoEvent }) {
  const nivelOrden = useNivelOrden()
  const { className: estiloNivel, Icon: IconoNivel } = nivelStyle(evento.nivel, nivelOrden)
  const estilo = evento.enforcement
    ? 'bg-risk-critical-bg text-risk-critical-text border-risk-critical-border ring-1 ring-risk-critical-border'
    : estiloNivel
  const Icono = evento.enforcement ? Siren : (IconoNivel ?? Siren)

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
