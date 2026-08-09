import { useState } from 'react'
import type { NotificacionesConfig } from '../types'

const EMAIL_RE = /^[^@\s]+@[^@\s]+\.[^@\s]+$/

type NotificacionesFormProps = {
  initial: NotificacionesConfig
  onSave: (config: NotificacionesConfig) => Promise<void>
  readOnly?: boolean
}

function NotificacionesForm({ initial, onSave, readOnly }: NotificacionesFormProps) {
  const [emails, setEmails] = useState<string[]>(initial.emails_admin)
  const [nuevoEmail, setNuevoEmail] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [status, setStatus] = useState<'idle' | 'saving' | 'success' | 'error'>('idle')

  function handleAgregar() {
    if (!EMAIL_RE.test(nuevoEmail)) {
      setError('el email no tiene formato valido')
      setStatus('error')
      return
    }
    if (emails.includes(nuevoEmail)) {
      setError('ese email ya esta en la lista')
      setStatus('error')
      return
    }
    setError(null)
    setStatus('idle')
    setEmails([...emails, nuevoEmail])
    setNuevoEmail('')
  }

  function handleQuitar(email: string) {
    setStatus('idle')
    setEmails(emails.filter((e) => e !== email))
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault()
    setError(null)
    setStatus('saving')
    try {
      await onSave({ emails_admin: emails })
      setStatus('success')
    } catch (err) {
      setError((err as Error).message)
      setStatus('error')
    }
  }

  return (
    <form onSubmit={handleSubmit} className="space-y-3">
      <div className="space-y-2">
        <span className="text-sm text-text">Emails admin</span>
        {emails.length === 0 && (
          <p className="text-sm text-text-muted">Ninguno configurado.</p>
        )}
        <ul className="space-y-1">
          {emails.map((email) => (
            <li key={email} className="flex items-center gap-2 text-sm text-text">
              <span className="w-64">{email}</span>
              <button
                type="button"
                disabled={readOnly}
                onClick={() => handleQuitar(email)}
                className="rounded-md border border-border px-2 py-0.5 text-xs text-text-muted hover:bg-surface-hover disabled:cursor-not-allowed disabled:opacity-50"
              >
                Quitar
              </button>
            </li>
          ))}
        </ul>
      </div>

      <div className="flex items-center gap-2">
        <input
          type="email"
          value={nuevoEmail}
          disabled={readOnly}
          onChange={(e) => setNuevoEmail(e.target.value)}
          placeholder="nuevo@email.com"
          className="w-64 rounded-md border border-border bg-surface px-2 py-1 text-sm text-text disabled:cursor-not-allowed disabled:bg-surface-hover disabled:text-text-muted"
        />
        <button
          type="button"
          disabled={readOnly}
          onClick={handleAgregar}
          className="rounded-md border border-border px-3 py-1 text-sm text-text hover:bg-surface-hover disabled:cursor-not-allowed disabled:opacity-50"
        >
          Agregar
        </button>
      </div>

      {error && (
        <p className="rounded-md border border-risk-critical-border bg-risk-critical-bg p-3 text-sm text-risk-critical-text">
          {error}
        </p>
      )}
      {status === 'success' && (
        <p className="rounded-md border border-risk-low-border bg-risk-low-bg p-3 text-sm text-risk-low-text">
          Emails guardados.
        </p>
      )}

      <button
        type="submit"
        disabled={status === 'saving' || readOnly}
        className="rounded-md bg-brand px-4 py-2 text-sm font-medium text-white transition-colors hover:bg-brand-hover disabled:cursor-not-allowed disabled:opacity-50"
      >
        {status === 'saving' ? 'Guardando...' : 'Guardar notificaciones'}
      </button>
    </form>
  )
}

export default NotificacionesForm
