import { useQuery } from '@tanstack/react-query'
import { ClipboardList } from 'lucide-react'
import { getAuditoria } from '../api/auditoria'
import type { AuditoriaEntryOut } from '../types'
import LoadingState from '../components/LoadingState'
import ErrorState from '../components/ErrorState'
import Card from '../components/Card'
import PageHeader from '../components/PageHeader'
import { formatFechaHora } from '../lib/formatFecha'
import { nivelLabel } from '../lib/nivelDisplay'
import { accionLabel } from '../lib/featureLabels'

type AuditEntry = AuditoriaEntryOut

const FORM_LABEL: Record<AuditEntry['form'], string> = {
  umbrales: 'Umbrales',
  acciones: 'Acción por nivel',
  reentrenamiento: 'Periodicidad de reentrenamiento',
  notificaciones: 'Notificaciones',
  aprendizaje: 'Umbral de aprendizaje',
  iam: 'Proveedores de identidad (IAM)',
  cuentas_servicio: 'Cuentas de servicio declaradas',
}

// Nombres internos de campo -> texto. Los niveles (keys de umbrales/acciones/
// notif_niveles) no estan aca: se rotulan con nivelLabel.
const CAMPO_LABEL: Record<string, string> = {
  emails_admin: 'Emails admin',
  notif_niveles: 'Notifica por email',
  periodo_dias: 'Período (días)',
  ventana_horaria: 'Ventana horaria',
  reentrenamiento_automatico: 'Reentrenamiento automático',
  umbral_usuario_nuevo_total_events: 'Eventos para salir de aprendizaje',
}

type Cambio = { key: string; label: string; before: unknown; after: unknown }

function esObjetoPlano(v: unknown): v is Record<string, unknown> {
  return typeof v === 'object' && v !== null && !Array.isArray(v)
}

function campoLabel(form: AuditEntry['form'], key: string): string {
  if (form === 'umbrales' || form === 'acciones') return nivelLabel(key)
  return CAMPO_LABEL[key] ?? key
}

/** Campos que cambiaron. Un sub-objeto (notif_niveles: {nivel: bool}) se abre
 * en una linea por nivel, en vez de mostrar el JSON entero de cada lado. */
function fieldDiff(form: AuditEntry['form'], before: unknown, after: unknown): Cambio[] {
  if (!esObjetoPlano(before) || !esObjetoPlano(after)) {
    return [{ key: '(valor)', label: 'Valor', before, after }]
  }
  const changed: Cambio[] = []
  for (const key of new Set([...Object.keys(before), ...Object.keys(after)])) {
    const b = before[key]
    const a = after[key]
    if (JSON.stringify(b) === JSON.stringify(a)) continue
    if (esObjetoPlano(a) && (esObjetoPlano(b) || b === undefined)) {
      const bb = b ?? {}
      for (const sub of new Set([...Object.keys(bb), ...Object.keys(a)])) {
        if (JSON.stringify(bb[sub]) !== JSON.stringify(a[sub])) {
          changed.push({ key: `${key}.${sub}`, label: `${campoLabel(form, key)}: ${nivelLabel(sub)}`, before: bb[sub], after: a[sub] })
        }
      }
    } else {
      changed.push({ key, label: campoLabel(form, key), before: b, after: a })
    }
  }
  return changed
}

function formatValor(form: AuditEntry['form'], v: unknown): string {
  if (v === undefined || v === null) return '—'
  if (typeof v === 'boolean') return v ? 'sí' : 'no'
  if (form === 'umbrales' && Array.isArray(v) && v.length === 2 && v.every((n) => typeof n === 'number')) {
    // El ultimo nivel cierra en 100.0001 (rango semiabierto): se muestra 100.
    return `${v[0]} a ${Math.min(v[1], 100)}`
  }
  if (form === 'acciones' && typeof v === 'string') return accionLabel(v)
  if (Array.isArray(v)) {
    // proveedores IAM: lista de objetos; se muestra nombre (tipo), nunca secret_env ni URL.
    return v.length ? v.map((x) => (esObjetoPlano(x) ? `${x.nombre} (${x.tipo})` : String(x))).join(', ') : '(ninguno)'
  }
  if (typeof v === 'string' || typeof v === 'number') return String(v)
  return JSON.stringify(v)
}

function EntryRow({ entry }: { entry: AuditEntry }) {
  // Primer cambio registrado (before null): se listan todos los campos del after.
  const diff = fieldDiff(entry.form, entry.before ?? {}, entry.after)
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
        <ul className="space-y-1 text-sm">
          {diff.map((d) => (
            <li key={d.key} className="text-text-secondary" title={d.key}>
              <span className="text-text">{d.label}</span>:{' '}
              {entry.before === null ? (
                <span className="text-text">{formatValor(entry.form, d.after)}</span>
              ) : (
                <>
                  <span className="line-through decoration-text-muted">{formatValor(entry.form, d.before)}</span> →{' '}
                  <span className="font-medium text-text">{formatValor(entry.form, d.after)}</span>
                </>
              )}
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
      <PageHeader
        icon={ClipboardList}
        title="Auditoría de configuración"
        description="Historial de cambios de configuración: umbrales, acciones, periodicidad de reentrenamiento, notificaciones y umbral de aprendizaje."
      />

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
