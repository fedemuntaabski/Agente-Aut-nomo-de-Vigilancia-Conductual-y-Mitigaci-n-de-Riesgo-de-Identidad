import { useState } from 'react'
import { KeyRound } from 'lucide-react'
import { setDashboardKey } from '../lib/dashboardAuth'

type AdminKeyFormProps = {
  invalid?: boolean
  onSubmit: () => void
}

function AdminKeyForm({ invalid, onSubmit }: AdminKeyFormProps) {
  const [key, setKey] = useState('')

  function handleSubmit(e: React.FormEvent) {
    e.preventDefault()
    if (!key.trim()) return
    setDashboardKey(key.trim())
    onSubmit()
  }

  return (
    <div className="mx-auto max-w-sm rounded-md border border-border bg-surface p-4">
      <h1 className="mb-1 flex items-center gap-2 text-sm font-medium text-text">
        <KeyRound className="h-4 w-4 text-brand" />
        Acceso a configuración
      </h1>
      <p className="mb-3 text-xs text-text-muted">
        Ingresá la key del dashboard (<code>X-API-Key</code>). Se guarda solo para esta pestaña,
        no queda persistida entre sesiones del navegador.
      </p>
      <form onSubmit={handleSubmit} className="space-y-3">
        <input
          type="password"
          value={key}
          onChange={(e) => setKey(e.target.value)}
          placeholder="Key del dashboard"
          autoFocus
          className="w-full rounded-md border border-border bg-surface px-2 py-1.5 font-mono text-sm text-text"
        />
        {invalid && (
          <p className="rounded-md border border-risk-critical-border bg-risk-critical-bg p-2 text-sm text-risk-critical-text">
            Clave inválida.
          </p>
        )}
        <button
          type="submit"
          className="rounded-md bg-brand px-4 py-2 text-sm font-medium text-white transition-colors hover:bg-brand-hover"
        >
          Entrar
        </button>
      </form>
    </div>
  )
}

export default AdminKeyForm
