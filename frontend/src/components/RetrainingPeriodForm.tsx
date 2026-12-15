import { useState } from 'react'
import {
  PERIODO_REENTRENAMIENTO_MAX_DIAS,
  PERIODO_REENTRENAMIENTO_MIN_DIAS,
  VENTANA_HORARIA_RE,
} from '../types/schemas'
import FormStatusMessage from './FormStatusMessage'

type RetrainingPeriodFormProps = {
  initial: number
  initialVentana: string | null
  onSave: (periodoDias: number, ventanaHoraria: string | null) => Promise<void>
  readOnly?: boolean
}

function RetrainingPeriodForm({ initial, initialVentana, onSave, readOnly }: RetrainingPeriodFormProps) {
  const [periodoDias, setPeriodoDias] = useState(initial)
  const [ventanaHoraria, setVentanaHoraria] = useState(initialVentana ?? '')
  const [error, setError] = useState<string | null>(null)
  const [status, setStatus] = useState<'idle' | 'saving' | 'success' | 'error'>('idle')

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault()
    if (periodoDias < PERIODO_REENTRENAMIENTO_MIN_DIAS || periodoDias > PERIODO_REENTRENAMIENTO_MAX_DIAS) {
      setError(
        `La periodicidad debe estar entre ${PERIODO_REENTRENAMIENTO_MIN_DIAS} y ${PERIODO_REENTRENAMIENTO_MAX_DIAS} días.`,
      )
      setStatus('error')
      return
    }
    if (ventanaHoraria.trim() !== '' && !VENTANA_HORARIA_RE.test(ventanaHoraria.trim())) {
      setError('La ventana horaria debe tener formato "HH:MM-HH:MM" (24 hs), por ejemplo 22:00-02:00.')
      setStatus('error')
      return
    }
    setError(null)
    setStatus('saving')
    try {
      await onSave(periodoDias, ventanaHoraria.trim() === '' ? null : ventanaHoraria.trim())
      setStatus('success')
    } catch (err) {
      setError((err as Error).message)
      setStatus('error')
    }
  }

  return (
    <div className="mx-auto max-w-xs">
      <div className="text-center">
        <span className="text-xs font-medium uppercase tracking-wide text-text-muted">
          Periodicidad actual
        </span>
        <p className="font-mono text-4xl font-semibold text-brand sm:text-5xl">
          {initial}
          <span className="ml-1.5 text-base font-normal text-text-secondary">días</span>
        </p>
      </div>

      <form
        onSubmit={handleSubmit}
        className="mt-4 flex flex-col items-center gap-3 border-t border-border pt-4 text-center"
      >
        <label className="flex items-center gap-2 text-sm text-text">
          <span className="w-40">Nuevo valor (días)</span>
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
            className="w-24 rounded-md border border-border bg-surface px-2 py-1.5 font-mono text-sm text-text transition-colors hover:border-border-strong disabled:cursor-not-allowed disabled:bg-surface-hover disabled:text-text-muted"
          />
        </label>

        <label className="flex items-center gap-2 text-sm text-text">
          <span className="w-40">Ventana horaria</span>
          <input
            type="text"
            placeholder="HH:MM-HH:MM"
            value={ventanaHoraria}
            disabled={readOnly}
            onChange={(e) => {
              setStatus('idle')
              setVentanaHoraria(e.target.value)
            }}
            className="w-32 rounded-md border border-border bg-surface px-2 py-1.5 font-mono text-sm text-text transition-colors hover:border-border-strong disabled:cursor-not-allowed disabled:bg-surface-hover disabled:text-text-muted"
          />
        </label>

        <FormStatusMessage
          status={status}
          successText="Periodicidad guardada."
          errors={error ? [error] : []}
        />

        <button
          type="submit"
          disabled={status === 'saving' || readOnly}
          className="rounded-md bg-brand px-4 py-2 text-sm font-medium text-white transition-colors hover:bg-brand-hover disabled:cursor-not-allowed disabled:opacity-50"
        >
          {status === 'saving' ? 'Guardando...' : 'Guardar periodicidad'}
        </button>
      </form>
    </div>
  )
}

export default RetrainingPeriodForm
