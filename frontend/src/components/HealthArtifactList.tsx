function HealthArtifactList({ detalle }: { detalle: Record<string, boolean> }) {
  return (
    <ul className="divide-y divide-slate-100 rounded-md border border-slate-200">
      {Object.entries(detalle).map(([nombre, ok]) => (
        <li key={nombre} className="flex items-center justify-between px-3 py-2 text-sm">
          <span className="text-slate-700">{nombre}</span>
          <span className={ok ? 'text-green-700' : 'text-red-700'}>{ok ? 'OK' : 'FALLA'}</span>
        </li>
      ))}
    </ul>
  )
}

export default HealthArtifactList
