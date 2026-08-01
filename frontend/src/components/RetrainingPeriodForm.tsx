import { useState } from 'react'
import { PERIODO_REENTRENAMIENTO_MAX_DIAS, PERIODO_REENTRENAMIENTO_MIN_DIAS } from '../types/schemas'

type RetrainingPeriodFormProps = {
  initial: number
  onSave: (periodoDias: number) => Promise<void>
  readOnly?: boolean
}

function RetrainingPeriodForm({ initial, onSave, readOnly }: RetrainingPeriodFormProps) {
  const [periodoDias, setPeriodoDias] = useState(initial)
  const [error, setError] = useState<string | null>(null)
  const [status, setStatus] = useState<'idle' | 'saving' | 'success' | 'error'>('idle')

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault()
    if (periodoDias < PERIODO_REENTRENAMIENTO_MIN_DIAS || periodoDias > PERIODO_REENTRENAMIENTO_MAX_DIAS) {
      setError(
        `periodo_dias debe estar entre ${PERIODO_REENTRENAMIENTO_MIN_DIAS} y ${PERIODO_REENTRENAMIENTO_MAX_DIAS} dias`,
      )
      setStatus('error')
      return
    }
    setError(null)
    setStatus('saving')
    try {
      await onSave(periodoDias)
      setStatus('success')
    } catch (err) {
      setError((err as Error).message)
      setStatus('error')
    }
  }

  return (
    <form onSubmit={handleSubmit} className="space-y-3">
      <label className="flex items-center gap-2 text-sm text-text">
        <span className="w-40">Periodicidad (días)</span>
        <input
          type="number"
          min={PERIODO_REENTRENAMIENTO_MIN_DIAS}
          max={PERIODO_REENTRENAMIENTO_MAX_DIAS}
          value={periodoDias}
          disabled={readOnly}
          onChange={(e) => {
            setStatus('idle')
            setPeriodoDias(Number(e.target.value))
          }}
          className="w-24 rounded-md border border-border bg-surface px-2 py-1 font-mono text-sm text-text disabled:cursor-not-allowed disabled:bg-surface-hover disabled:text-text-muted"
        />
      </label>

      {error && (
        <p className="rounded-md border border-risk-critical-border bg-risk-critical-bg p-3 text-sm text-risk-critical-text">
          {error}
        </p>
      )}
      {status === 'success' && (
        <p className="rounded-md border border-risk-low-border bg-risk-low-bg p-3 text-sm text-risk-low-text">
          Periodicidad guardada.
        </p>
      )}

      <button
        type="submit"
        disabled={status === 'saving' || readOnly}
        className="rounded-md bg-brand px-4 py-2 text-sm font-medium text-white transition-colors hover:bg-brand-hover disabled:cursor-not-allowed disabled:opacity-50"
      >
        {status === 'saving' ? 'Guardando...' : 'Guardar periodicidad'}
      </button>
    </form>
  )
}

export default RetrainingPeriodForm
