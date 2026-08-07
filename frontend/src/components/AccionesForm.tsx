import { useState } from 'react'
import { ACCION_ID_VALUES, AccionesConfigSchema, NIVEL_ORDEN } from '../types/schemas'
import type { AccionesConfig } from '../types'

type AccionesFormProps = {
  initial: AccionesConfig
  onSave: (config: AccionesConfig) => Promise<void>
  readOnly?: boolean
}

const ACCION_LABEL: Record<(typeof ACCION_ID_VALUES)[number], string> = {
  alertar: 'Alertar',
  terminar_procesos: 'Terminar procesos',
  denegar_carpeta: 'Denegar carpeta',
  terminar_y_denegar: 'Terminar y denegar',
  suspender_proceso: 'Suspender proceso',
  notificar_admin: 'Notificar admin',
}

function AccionesForm({ initial, onSave, readOnly }: AccionesFormProps) {
  const [acciones, setAcciones] = useState(initial)
  const [errors, setErrors] = useState<string[]>([])
  const [status, setStatus] = useState<'idle' | 'saving' | 'success' | 'error'>('idle')

  function handleChange(nivel: (typeof NIVEL_ORDEN)[number], accionId: (typeof ACCION_ID_VALUES)[number]) {
    setStatus('idle')
    setAcciones((prev) => ({ ...prev, [nivel]: accionId }))
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault()
    const result = AccionesConfigSchema.safeParse(acciones)
    if (!result.success) {
      setErrors(result.error.issues.map((issue) => issue.message))
      setStatus('error')
      return
    }
    setErrors([])
    setStatus('saving')
    try {
      await onSave(acciones)
      setStatus('success')
    } catch (err) {
      setErrors([(err as Error).message])
      setStatus('error')
    }
  }

  return (
    <form onSubmit={handleSubmit} className="space-y-3">
      {NIVEL_ORDEN.map((nivel) => (
        <label key={nivel} className="flex items-center gap-2 text-sm text-text">
          <span className="w-24 capitalize">{nivel}</span>
          <select
            value={acciones[nivel]}
            onChange={(e) => handleChange(nivel, e.target.value as (typeof ACCION_ID_VALUES)[number])}
            disabled={readOnly}
            className="rounded-md border border-border bg-surface px-2 py-1 text-sm text-text disabled:cursor-not-allowed disabled:opacity-50"
          >
            {ACCION_ID_VALUES.map((accionId) => (
              <option key={accionId} value={accionId}>
                {ACCION_LABEL[accionId]}
              </option>
            ))}
          </select>
        </label>
      ))}

      {errors.length > 0 && (
        <ul className="list-inside list-disc rounded-md border border-risk-critical-border bg-risk-critical-bg p-3 text-sm text-risk-critical-text">
          {errors.map((msg) => (
            <li key={msg}>{msg}</li>
          ))}
        </ul>
      )}
      {status === 'success' && (
        <p className="rounded-md border border-risk-low-border bg-risk-low-bg p-3 text-sm text-risk-low-text">
          Acciones guardadas.
        </p>
      )}

      <button
        type="submit"
        disabled={status === 'saving' || readOnly}
        className="rounded-md bg-brand px-4 py-2 text-sm font-medium text-white transition-colors hover:bg-brand-hover disabled:cursor-not-allowed disabled:opacity-50"
      >
        {status === 'saving' ? 'Guardando...' : 'Guardar acciones'}
      </button>
    </form>
  )
}

export default AccionesForm
