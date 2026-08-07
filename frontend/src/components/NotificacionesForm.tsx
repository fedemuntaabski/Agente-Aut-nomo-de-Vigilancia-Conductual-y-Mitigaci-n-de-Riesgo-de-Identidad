import { useState } from 'react'
import type { NotificacionesConfig } from '../types'

const EMAIL_RE = /^[^@\s]+@[^@\s]+\.[^@\s]+$/

type NotificacionesFormProps = {
  initial: NotificacionesConfig
  onSave: (config: NotificacionesConfig) => Promise<void>
  readOnly?: boolean
}

function NotificacionesForm({ initial, onSave, readOnly }: NotificacionesFormProps) {
  const [emailAdmin, setEmailAdmin] = useState(initial.email_admin ?? '')
  const [error, setError] = useState<string | null>(null)
  const [status, setStatus] = useState<'idle' | 'saving' | 'success' | 'error'>('idle')

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault()
    if (!EMAIL_RE.test(emailAdmin)) {
      setError('email_admin no tiene formato de email valido')
      setStatus('error')
      return
    }
    setError(null)
    setStatus('saving')
    try {
      await onSave({ email_admin: emailAdmin })
      setStatus('success')
    } catch (err) {
      setError((err as Error).message)
      setStatus('error')
    }
  }

  return (
    <form onSubmit={handleSubmit} className="space-y-3">
      <label className="flex items-center gap-2 text-sm text-text">
        <span className="w-40">Email admin</span>
        <input
          type="email"
          value={emailAdmin}
          disabled={readOnly}
          onChange={(e) => {
            setStatus('idle')
            setEmailAdmin(e.target.value)
          }}
          className="w-64 rounded-md border border-border bg-surface px-2 py-1 text-sm text-text disabled:cursor-not-allowed disabled:bg-surface-hover disabled:text-text-muted"
        />
      </label>

      {error && (
        <p className="rounded-md border border-risk-critical-border bg-risk-critical-bg p-3 text-sm text-risk-critical-text">
          {error}
        </p>
      )}
      {status === 'success' && (
        <p className="rounded-md border border-risk-low-border bg-risk-low-bg p-3 text-sm text-risk-low-text">
          Email guardado.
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
