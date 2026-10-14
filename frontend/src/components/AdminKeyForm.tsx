import { useState } from 'react'
import { KeyRound } from 'lucide-react'

type AdminKeyFormProps = {
  /** Mensaje de error a mostrar (credenciales o conexion), o null. */
  error?: string | null
  pending?: boolean
  onSubmit: (username: string, password: string) => void
}

function AdminKeyForm({ error, pending, onSubmit }: AdminKeyFormProps) {
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')

  function handleSubmit(e: React.FormEvent) {
    e.preventDefault()
    if (!username.trim() || !password) return
    onSubmit(username.trim(), password)
  }

  return (
    <div className="mx-auto w-full max-w-sm rounded-md border border-border bg-surface p-6 shadow-card-md">
      <h1 className="mb-1 flex items-center gap-2 text-sm font-medium text-text">
        <KeyRound className="h-4 w-4 text-brand" />
        Acceso a configuración
      </h1>
      <p className="mb-4 text-xs text-text-muted">
        Ingresá tu usuario y contraseña del dashboard. La sesión se guarda solo para esta
        pestaña, no queda persistida entre sesiones del navegador.
      </p>
      <form onSubmit={handleSubmit} className="space-y-3">
        <input
          type="text"
          value={username}
          onChange={(e) => setUsername(e.target.value)}
          placeholder="Usuario"
          autoFocus
          className="w-full rounded-md border border-border bg-surface px-3 py-2 text-sm text-text transition-colors hover:border-border-strong"
        />
        <input
          type="password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          placeholder="Contraseña"
          className="w-full rounded-md border border-border bg-surface px-3 py-2 text-sm text-text transition-colors hover:border-border-strong"
        />
        {error && (
          <p className="rounded-md border border-risk-critical-border bg-risk-critical-bg p-2 text-sm text-risk-critical-text">
            {error}
          </p>
        )}
        <button
          type="submit"
          disabled={pending}
          className="rounded-md bg-brand px-4 py-2 text-sm font-medium text-white transition-colors hover:bg-brand-hover disabled:opacity-60"
        >
          {pending ? 'Ingresando...' : 'Entrar'}
        </button>
      </form>
    </div>
  )
}

export default AdminKeyForm
