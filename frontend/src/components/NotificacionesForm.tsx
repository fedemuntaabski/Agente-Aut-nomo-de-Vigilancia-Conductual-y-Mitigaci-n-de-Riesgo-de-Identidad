import { useState } from 'react'
import type { NotificacionesConfig } from '../types'
import { useNivelOrden } from '../hooks/useNivelOrden'
import { nivelLabel, nivelStyle } from '../lib/nivelDisplay'
import FormStatusMessage from './FormStatusMessage'

const EMAIL_RE = /^[^@\s]+@[^@\s]+\.[^@\s]+$/

type NotificacionesFormProps = {
  initial: NotificacionesConfig
  onSave: (config: NotificacionesConfig) => Promise<void>
  readOnly?: boolean
}

function NotificacionesForm({ initial, onSave, readOnly }: NotificacionesFormProps) {
  const [emails, setEmails] = useState<string[]>(initial.emails_admin)
  const [nuevoEmail, setNuevoEmail] = useState('')
  const [notifNiveles, setNotifNiveles] = useState(initial.notif_niveles)
  const [error, setError] = useState<string | null>(null)
  const [status, setStatus] = useState<'idle' | 'saving' | 'success' | 'error'>('idle')
  // Orden de las filas: el de umbrales vigente, filtrado a las keys que
  // efectivamente tiene `notif_niveles` (mismo conjunto por invariante del backend).
  const nivelOrdenCompleto = useNivelOrden()
  const nivelOrden = nivelOrdenCompleto.filter((n) => n in notifNiveles)

  function handleAgregar() {
    if (!EMAIL_RE.test(nuevoEmail)) {
      setError('El email no tiene un formato válido.')
      setStatus('error')
      return
    }
    if (emails.includes(nuevoEmail)) {
      setError('Ese email ya está en la lista.')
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
      await onSave({ emails_admin: emails, notif_niveles: notifNiveles })
      setStatus('success')
    } catch (err) {
      setError((err as Error).message)
      setStatus('error')
    }
  }

  return (
    <form onSubmit={handleSubmit} className="space-y-3">
      <div className="space-y-2">
        <span className="text-sm text-text">Notificar por email al llegar a nivel</span>
        <div className="flex flex-wrap gap-2" role="group" aria-label="Niveles a notificar">
          {nivelOrden.map((nivel) => {
            const selected = notifNiveles[nivel]
            const { Icon } = nivelStyle(nivel, nivelOrdenCompleto)
            return (
              <button
                key={nivel}
                type="button"
                role="checkbox"
                aria-checked={selected}
                disabled={readOnly}
                onClick={() => {
                  setStatus('idle')
                  setNotifNiveles((prev) => ({ ...prev, [nivel]: !prev[nivel] }))
                }}
                className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1.5 text-sm font-medium transition-colors disabled:cursor-not-allowed disabled:opacity-50 ${
                  selected
                    ? nivelStyle(nivel, nivelOrdenCompleto).className
                    : 'border-border bg-surface text-text-secondary hover:border-border-strong hover:text-text'
                }`}
              >
                {selected && Icon && <Icon className="h-3.5 w-3.5" />}
                {nivelLabel(nivel)}
              </button>
            )
          })}
        </div>
      </div>

      <div className="space-y-2">
        <span className="text-sm text-text">Emails admin</span>
        {emails.length === 0 && (
          <p className="text-sm text-text-muted">Ninguno configurado.</p>
        )}
        <ul className="space-y-1">
          {emails.map((email) => (
            <li
              key={email}
              className="flex items-center gap-2 rounded-md px-2 py-1 text-sm text-text hover:bg-surface-hover"
            >
              <span className="w-64 font-mono">{email}</span>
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
          className="w-64 rounded-md border border-border bg-surface px-2 py-1.5 text-sm text-text transition-colors hover:border-border-strong disabled:cursor-not-allowed disabled:bg-surface-hover disabled:text-text-muted"
        />
        <button
          type="button"
          disabled={readOnly}
          onClick={handleAgregar}
          className="rounded-md border border-border px-3 py-1.5 text-sm text-text hover:bg-surface-hover disabled:cursor-not-allowed disabled:opacity-50"
        >
          Agregar
        </button>
      </div>

      <FormStatusMessage
        status={status}
        successText="Emails guardados."
        errors={error ? [error] : []}
      />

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
