import { CheckCircle2, XCircle } from 'lucide-react'

function HealthArtifactList({ detalle }: { detalle: Record<string, boolean> }) {
  return (
    <ul className="divide-y divide-border rounded-md border border-border bg-surface">
      {Object.entries(detalle).map(([nombre, ok]) => (
        <li key={nombre} className="flex items-center justify-between px-3 py-2 text-sm">
          <span className="text-text-secondary">{nombre}</span>
          <span className={`inline-flex items-center gap-1 font-mono ${ok ? 'text-risk-low-text' : 'text-risk-critical-text'}`}>
            {ok ? <CheckCircle2 className="h-4 w-4" /> : <XCircle className="h-4 w-4" />}
            {ok ? 'OK' : 'FALLA'}
          </span>
        </li>
      ))}
    </ul>
  )
}

export default HealthArtifactList
