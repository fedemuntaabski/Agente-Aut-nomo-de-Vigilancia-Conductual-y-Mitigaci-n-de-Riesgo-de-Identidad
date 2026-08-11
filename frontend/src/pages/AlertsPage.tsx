import { useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { ShieldCheck } from 'lucide-react'
import { useUsersList } from '../hooks/useUsersList'
import RiskBadge from '../components/RiskBadge'
import LoadingState from '../components/LoadingState'
import ErrorState from '../components/ErrorState'
import RecentActivityPanel from '../components/RecentActivityPanel'
import TableShell from '../components/TableShell'
import EmptyRow from '../components/EmptyRow'
import { useRowPulse } from '../hooks/useDemoEvents'
import { acknowledge, isAcknowledged } from '../lib/alertAck'
import type { Nivel } from '../types'

const ALERT_NIVELES: Nivel[] = ['alto', 'critico']
const NIVEL_PESO: Record<string, number> = { critico: 0, alto: 1 }

function AlertsPage() {
  const { data, isPending, isError, error, refetch } = useUsersList({ limit: 100, offset: 0 })
  // Fuerza a releer sessionStorage tras reconocer una alerta (el storage en sí no
  // dispara re-render de React).
  const [, forceUpdate] = useState(0)
  const rowPulse = useRowPulse()

  const alertas = useMemo(() => {
    if (!data) return []
    return [...data.items]
      .filter((u) => ALERT_NIVELES.includes(u.nivel_sugerido))
      .sort((a, b) => NIVEL_PESO[a.nivel_sugerido ?? ''] - NIVEL_PESO[b.nivel_sugerido ?? ''])
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [data])

  if (isPending) return <LoadingState label="Cargando alertas..." />
  if (isError) return <ErrorState message={(error as Error).message} onRetry={refetch} />

  return (
    <div>
      <h1 className="page-title mb-1 text-text">
        Alertas <span className="font-mono text-text-secondary">({alertas.length})</span>
      </h1>
      <p className="mb-4 text-xs text-text-muted">
        Alertas derivadas de los usuarios en nivel <span className="font-mono">alto</span> o{' '}
        <span className="font-mono">critico</span> del listado operacional. No hay historial
        persistente ni notificaciones push: "reconocer" solo oculta el resaltado de "nueva" en
        esta pestaña, mientras dure la sesión del navegador.
      </p>

      <RecentActivityPanel />

      <TableShell>
        <table className="w-full min-w-[560px] border-collapse text-left text-sm">
          <thead className="bg-surface-hover text-text-secondary">
            <tr>
              <th className="border-b border-border px-3 py-2 font-medium">UID</th>
              <th className="border-b border-border px-3 py-2 font-medium">Nivel</th>
              <th className="border-b border-border px-3 py-2 font-medium">Acción</th>
              <th className="border-b border-border px-3 py-2 font-medium">Última actividad</th>
              <th className="border-b border-border px-3 py-2 font-medium">Estado</th>
            </tr>
          </thead>
          <tbody>
            {alertas.map((u) => {
              const nueva = !isAcknowledged(u.uid)
              return (
                <tr
                  key={u.uid}
                  className={`border-b border-border bg-surface transition-colors last:border-b-0 hover:bg-surface-hover ${
                    nueva ? 'border-l-2 border-l-risk-critical-text' : 'border-l-2 border-l-transparent'
                  } ${rowPulse(u.uid, u.nivel_sugerido)}`}
                >
                  <td className="px-3 py-2 font-mono">
                    <Link
                      to={`/usuarios/${encodeURIComponent(u.uid)}`}
                      className="text-text hover:text-brand hover:underline"
                    >
                      {u.uid}
                    </Link>
                  </td>
                  <td className="px-3 py-2">
                    <RiskBadge nivel={u.nivel_sugerido} />
                  </td>
                  <td className="px-3 py-2 text-text-secondary">
                    {u.accion_sugerida ?? '—'}
                  </td>
                  <td className="px-3 py-2 font-mono text-text-secondary">
                    {u.ultima_actividad ?? '—'}
                  </td>
                  <td className="px-3 py-2">
                    {nueva ? (
                      <button
                        type="button"
                        aria-label={`Reconocer alerta de ${u.uid}`}
                        onClick={() => {
                          acknowledge(u.uid)
                          forceUpdate((v) => v + 1)
                        }}
                        className="rounded-md border border-border-strong px-2 py-1 text-xs font-medium text-text-secondary transition-colors hover:border-brand hover:bg-brand/10 hover:text-brand"
                      >
                        Reconocer
                      </button>
                    ) : (
                      <span className="text-xs text-text-muted">Reconocida</span>
                    )}
                  </td>
                </tr>
              )
            })}
            {alertas.length === 0 && (
              <EmptyRow colSpan={5} icon={ShieldCheck} message="Sin alertas activas." />
            )}
          </tbody>
        </table>
      </TableShell>
    </div>
  )
}

export default AlertsPage
