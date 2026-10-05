import { useQuery } from '@tanstack/react-query'
import { ClipboardList } from 'lucide-react'
import { getAuditoria } from '../api/auditoria'
import type { AuditoriaEntryOut } from '../types'
import LoadingState from '../components/LoadingState'
import ErrorState from '../components/ErrorState'
import Card from '../components/Card'
import { formatFechaHora } from '../lib/formatFecha'

type AuditEntry = AuditoriaEntryOut

const FORM_LABEL: Record<AuditEntry['form'], string> = {
  umbrales: 'Umbrales',
  acciones: 'Acción por nivel',
  reentrenamiento: 'Periodicidad de reentrenamiento',
  notificaciones: 'Notificaciones',
  aprendizaje: 'Umbral de aprendizaje',
}

function fieldDiff(before: unknown, after: unknown): { key: string; before: unknown; after: unknown }[] {
  if (typeof before !== 'object' || before === null || typeof after !== 'object' || after === null) {
    return [{ key: '(valor)', before, after }]
  }
  const keys = new Set([...Object.keys(before), ...Object.keys(after)])
  const changed: { key: string; before: unknown; after: unknown }[] = []
  for (const key of keys) {
    const b = (before as Record<string, unknown>)[key]
    const a = (after as Record<string, unknown>)[key]
    if (JSON.stringify(b) !== JSON.stringify(a)) changed.push({ key, before: b, after: a })
  }
  return changed
}

function EntryRow({ entry }: { entry: AuditEntry }) {
  const diff = fieldDiff(entry.before, entry.after)
  return (
    <Card className="p-3">
      <div className="mb-2 flex flex-wrap items-center justify-between gap-2 text-sm">
        <span className="font-medium text-text">{FORM_LABEL[entry.form]}</span>
        <span className="font-mono text-xs text-text-muted">
          {formatFechaHora(entry.timestamp)} · actor {entry.actor}
        </span>
      </div>
      {diff.length === 0 ? (
        <p className="text-xs text-text-muted">Sin cambios detectables entre valores.</p>
      ) : (
        <ul className="space-y-1 font-mono text-xs">
          {diff.map((d) => (
            <li key={d.key} className="text-text-secondary">
              <span className="text-text">{d.key}</span>: {JSON.stringify(d.before)} →{' '}
              <span className="text-text">{JSON.stringify(d.after)}</span>
            </li>
          ))}
        </ul>
      )}
    </Card>
  )
}

function AuditoriaPage() {
  const { data, isPending, isError, error, refetch } = useQuery({
    queryKey: ['auditoria'],
    queryFn: getAuditoria,
  })

  if (isPending) return <LoadingState label="Cargando historial de auditoría..." />
  if (isError) return <ErrorState message={(error as Error).message} onRetry={refetch} />
  if (!data.postgres_ok) {
    return (
      <ErrorState
        message="El historial no está disponible en este momento: no se pudo consultar la auditoría."
        onRetry={refetch}
      />
    )
  }

  return (
    <div>
      <h1 className="page-title mb-1 text-text">Auditoría de configuración</h1>
      <p className="mb-4 text-xs text-text-muted">
        Historial de cambios de configuración: umbrales, acciones, periodicidad de
        reentrenamiento, notificaciones y umbral de aprendizaje.
      </p>

      {data.items.length === 0 ? (
        <div className="flex flex-col items-center gap-2 rounded-md border border-border bg-surface py-10 text-text-muted">
          <ClipboardList className="h-5 w-5" />
          <span className="text-sm">Sin cambios registrados.</span>
        </div>
      ) : (
        <div className="space-y-3">
          {data.items.map((entry, i) => (
            <EntryRow key={`${entry.timestamp}-${i}`} entry={entry} />
          ))}
        </div>
      )}
    </div>
  )
}

export default AuditoriaPage
