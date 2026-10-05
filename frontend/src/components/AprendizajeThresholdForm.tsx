import { useState } from 'react'
import { UMBRAL_APRENDIZAJE_MAX, UMBRAL_APRENDIZAJE_MIN } from '../types/schemas'
import FormStatusMessage from './FormStatusMessage'

type AprendizajeThresholdFormProps = {
  initial: number
  onSave: (umbral: number) => Promise<void>
  readOnly?: boolean
}

function AprendizajeThresholdForm({ initial, onSave, readOnly }: AprendizajeThresholdFormProps) {
  const [umbral, setUmbral] = useState(initial)
  const [error, setError] = useState<string | null>(null)
  const [status, setStatus] = useState<'idle' | 'saving' | 'success' | 'error'>('idle')

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault()
    if (umbral < UMBRAL_APRENDIZAJE_MIN || umbral > UMBRAL_APRENDIZAJE_MAX) {
      setError(
        `El umbral de aprendizaje debe estar entre ${UMBRAL_APRENDIZAJE_MIN} y ${UMBRAL_APRENDIZAJE_MAX} eventos.`,
      )
      setStatus('error')
      return
    }
    setError(null)
    setStatus('saving')
    try {
      await onSave(umbral)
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
          Umbral actual
        </span>
        <p className="font-mono text-4xl font-semibold text-brand sm:text-5xl">
          {initial}
          <span className="ml-1.5 text-base font-normal text-text-secondary">eventos</span>
        </p>
      </div>

      <form
        onSubmit={handleSubmit}
        className="mt-4 flex flex-col items-center gap-3 border-t border-border pt-4 text-center"
      >
        <label className="flex items-center gap-2 text-sm text-text">
          <span className="w-40">Nuevo valor (eventos)</span>
          <input
            type="number"
            min={UMBRAL_APRENDIZAJE_MIN}
            max={UMBRAL_APRENDIZAJE_MAX}
            value={umbral}
            disabled={readOnly}
            onChange={(e) => {
              setStatus('idle')
              setUmbral(Number(e.target.value))
            }}
            className="w-24 rounded-md border border-border bg-surface px-2 py-1.5 font-mono text-sm text-text transition-colors hover:border-border-strong disabled:cursor-not-allowed disabled:bg-surface-hover disabled:text-text-muted"
          />
        </label>

        <FormStatusMessage
          status={status}
          successText="Umbral guardado."
          errors={error ? [error] : []}
        />

        <button
          type="submit"
          disabled={status === 'saving' || readOnly}
          className="rounded-md bg-brand px-4 py-2 text-sm font-medium text-white transition-colors hover:bg-brand-hover disabled:cursor-not-allowed disabled:opacity-50"
        >
          {status === 'saving' ? 'Guardando...' : 'Guardar umbral'}
        </button>
      </form>
    </div>
  )
}

export default AprendizajeThresholdForm
