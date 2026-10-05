import { useState } from 'react'
import type { ReentrenamientoLogEntryIn, ReentrenamientoLogListOut } from '../types'
import Card from './Card'
import FormStatusMessage from './FormStatusMessage'
import { formatFecha, formatFechaHora } from '../lib/formatFecha'

type RetrainingLogFormProps = {
  data: ReentrenamientoLogListOut | undefined
  isPending: boolean
  isError: boolean
  onCreate: (entry: ReentrenamientoLogEntryIn) => Promise<void>
  readOnly?: boolean
}

function RetrainingLogForm({ data, isPending, isError, onCreate, readOnly }: RetrainingLogFormProps) {
  const [fecha, setFecha] = useState('')
  const [cantidadEventos, setCantidadEventos] = useState(0)
  const [variacionMetrica, setVariacionMetrica] = useState('')
  const [actor, setActor] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [status, setStatus] = useState<'idle' | 'saving' | 'success' | 'error'>('idle')

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault()
    if (!fecha) {
      setError('La fecha es obligatoria.')
      setStatus('error')
      return
    }
    if (variacionMetrica.trim() === '') {
      setError('La variación de métrica es obligatoria.')
      setStatus('error')
      return
    }
    if (actor !== '' && actor.trim() === '') {
      setError('El actor no puede ser solo espacios.')
      setStatus('error')
      return
    }
    setError(null)
    setStatus('saving')
    try {
      await onCreate({
        fecha,
        cantidad_eventos: cantidadEventos,
        variacion_metrica: variacionMetrica.trim(),
        actor: actor.trim() || undefined,
      })
      setStatus('success')
      setFecha('')
      setCantidadEventos(0)
      setVariacionMetrica('')
      setActor('')
    } catch (err) {
      setError((err as Error).message)
      setStatus('error')
    }
  }

  return (
    <div className="space-y-4">
      <form onSubmit={handleSubmit} className="flex flex-wrap items-end gap-3">
        <label className="flex flex-col gap-1 text-sm text-text">
          <span className="text-xs text-text-muted">Fecha</span>
          <input
            type="date"
            value={fecha}
            disabled={readOnly}
            onChange={(e) => {
              setStatus('idle')
              setFecha(e.target.value)
            }}
            className="rounded-md border border-border bg-surface px-2 py-1.5 font-mono text-sm text-text transition-colors hover:border-border-strong disabled:cursor-not-allowed disabled:bg-surface-hover disabled:text-text-muted"
          />
        </label>

        <label className="flex flex-col gap-1 text-sm text-text">
          <span className="text-xs text-text-muted">Eventos usados</span>
          <input
            type="number"
            min={0}
            value={cantidadEventos}
            disabled={readOnly}
            onChange={(e) => {
              setStatus('idle')
              setCantidadEventos(Number(e.target.value))
            }}
            className="w-32 rounded-md border border-border bg-surface px-2 py-1.5 font-mono text-sm text-text transition-colors hover:border-border-strong disabled:cursor-not-allowed disabled:bg-surface-hover disabled:text-text-muted"
          />
        </label>

        <label className="flex flex-1 flex-col gap-1 text-sm text-text">
          <span className="text-xs text-text-muted">Variación de métrica</span>
          <input
            type="text"
            placeholder='ej. "AUC 0.91 -> 0.93"'
            value={variacionMetrica}
            disabled={readOnly}
            onChange={(e) => {
              setStatus('idle')
              setVariacionMetrica(e.target.value)
            }}
            className="min-w-48 rounded-md border border-border bg-surface px-2 py-1.5 text-sm text-text transition-colors hover:border-border-strong disabled:cursor-not-allowed disabled:bg-surface-hover disabled:text-text-muted"
          />
        </label>

        <label className="flex flex-col gap-1 text-sm text-text">
          <span className="text-xs text-text-muted">Actor</span>
          <input
            type="text"
            placeholder="ej. admin_juan"
            value={actor}
            disabled={readOnly}
            onChange={(e) => {
              setStatus('idle')
              setActor(e.target.value)
            }}
            className="min-w-32 rounded-md border border-border bg-surface px-2 py-1.5 text-sm text-text transition-colors hover:border-border-strong disabled:cursor-not-allowed disabled:bg-surface-hover disabled:text-text-muted"
          />
        </label>

        <button
          type="submit"
          disabled={status === 'saving' || readOnly}
          className="rounded-md bg-brand px-4 py-2 text-sm font-medium text-white transition-colors hover:bg-brand-hover disabled:cursor-not-allowed disabled:opacity-50"
        >
          {status === 'saving' ? 'Guardando...' : 'Registrar reentrenamiento'}
        </button>
      </form>

      <FormStatusMessage status={status} successText="Reentrenamiento registrado." errors={error ? [error] : []} />

      {isPending && <p className="text-sm text-text-muted">Cargando log...</p>}
      {isError && <p className="text-sm text-text-muted">No se pudo cargar el log de reentrenamientos.</p>}
      {data && !data.postgres_ok && (
        <p className="text-sm text-text-muted">El historial no está disponible en este momento: no se pudo consultar el log.</p>
      )}
      {data && data.postgres_ok && data.items.length === 0 && (
        <p className="text-sm text-text-muted">Sin reentrenamientos registrados.</p>
      )}
      {data && data.postgres_ok && data.items.length > 0 && (
        <div className="space-y-2">
          {data.items.map((entry, i) => (
            <Card key={`${entry.timestamp}-${i}`} className="p-3">
              <div className="flex flex-wrap items-center justify-between gap-2 text-sm">
                <span className="font-mono text-text">{formatFecha(entry.fecha)}</span>
                <span className="text-xs text-text-muted">
                  {entry.cantidad_eventos} eventos · {formatFechaHora(entry.timestamp)}
                  {entry.actor ? ` · actor ${entry.actor}` : ''}
                </span>
              </div>
              <p className="mt-1 text-sm text-text-secondary">{entry.variacion_metrica}</p>
            </Card>
          ))}
        </div>
      )}
    </div>
  )
}

export default RetrainingLogForm
