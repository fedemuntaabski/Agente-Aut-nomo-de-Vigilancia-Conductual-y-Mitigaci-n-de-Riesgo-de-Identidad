import StatusPill from './StatusPill'

function HealthArtifactList({ detalle }: { detalle: Record<string, boolean> }) {
  return (
    <ul className="divide-y divide-border rounded-md border border-border bg-surface shadow-card-sm">
      {Object.entries(detalle).map(([nombre, ok]) => (
        <li key={nombre} className="flex items-center justify-between px-3 py-2 text-sm">
          <span className="text-text-secondary">{nombre}</span>
          <StatusPill ok={ok} label={{ ok: 'OK', fail: 'FALLA' }} />
        </li>
      ))}
    </ul>
  )
}

export default HealthArtifactList
