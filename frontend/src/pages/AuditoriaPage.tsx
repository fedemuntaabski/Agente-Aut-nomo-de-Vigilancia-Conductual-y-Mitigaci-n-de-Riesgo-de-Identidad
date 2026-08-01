import { useState } from 'react'
import { getAuditLog, type AuditEntry } from '../lib/auditLog'

const FORM_LABEL: Record<AuditEntry['form'], string> = {
  umbrales: 'Umbrales',
  acciones: 'Acción por nivel',
  reentrenamiento: 'Periodicidad de reentrenamiento',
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
    <div className="rounded-md border border-border bg-surface p-3">
      <div className="mb-2 flex flex-wrap items-center justify-between gap-2 text-sm">
        <span className="font-medium text-text">{FORM_LABEL[entry.form]}</span>
        <span className="font-mono text-xs text-text-muted">
          {new Date(entry.timestamp).toLocaleString()} · actor {entry.actor}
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
    </div>
  )
}

function AuditoriaPage() {
  // Lectura única del registro local al montar; no hay polling porque no hay
  // backend que consultar (ver comentario en lib/auditLog.ts).
  const [entries] = useState(getAuditLog)

  return (
    <div>
      <h1 className="mb-1 text-lg font-semibold text-text">Auditoría de configuración</h1>
      <p className="mb-4 text-xs text-text-muted">
        Registro local de esta pestaña (sessionStorage): no persiste entre navegadores ni
        dispositivos, y se pierde al cerrarla. La versión real necesita un endpoint en la API
        (p. ej. <code>POST /config/auditoria</code>) para persistir esto en Postgres.
      </p>

      {entries.length === 0 ? (
        <p className="text-sm text-text-muted">Sin cambios registrados en esta sesión.</p>
      ) : (
        <div className="space-y-3">
          {entries.map((entry, i) => (
            <EntryRow key={`${entry.timestamp}-${i}`} entry={entry} />
          ))}
        </div>
      )}
    </div>
  )
}

export default AuditoriaPage
