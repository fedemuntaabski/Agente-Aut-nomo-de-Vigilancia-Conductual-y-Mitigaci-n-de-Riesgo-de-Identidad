import { useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { Filter, Users } from 'lucide-react'
import { useUsersList } from '../hooks/useUsersList'
import RiskBadge from '../components/RiskBadge'
import CoverageBadge from '../components/CoverageBadge'
import LearningProgressBadge from '../components/LearningProgressBadge'
import LoadingState from '../components/LoadingState'
import ErrorState from '../components/ErrorState'
import RecentActivityPanel from '../components/RecentActivityPanel'
import TableShell from '../components/TableShell'
import EmptyRow from '../components/EmptyRow'
import PageHeader from '../components/PageHeader'
import { useRowPulse } from '../hooks/useDemoEvents'
import { NIVEL_ORDEN } from '../types/schemas'
import type { Nivel } from '../types'

const NIVEL_PESO: Record<string, number> = { critico: 0, alto: 1, medio: 2, bajo: 3 }

const ROW_ACCENT: Record<string, string> = {
  critico: 'border-l-2 border-l-risk-critical-text',
  alto: 'border-l-2 border-l-risk-high-text',
  medio: 'border-l-2 border-l-transparent',
  bajo: 'border-l-2 border-l-transparent',
}

type FiltroNivel = Nivel | 'todos'

function UsersListPage() {
  const [filtro, setFiltro] = useState<FiltroNivel>('todos')
  const { data, isPending, isError, error, refetch } = useUsersList({ limit: 100, offset: 0 })
  const rowPulse = useRowPulse()

  const items = useMemo(() => {
    if (!data) return []
    const filtered = filtro === 'todos' ? data.items : data.items.filter((u) => u.nivel_sugerido === filtro)
    return [...filtered].sort((a, b) => {
      const pa = a.nivel_sugerido ? NIVEL_PESO[a.nivel_sugerido] : 4
      const pb = b.nivel_sugerido ? NIVEL_PESO[b.nivel_sugerido] : 4
      return pa - pb
    })
  }, [data, filtro])

  if (isPending) return <LoadingState label="Cargando usuarios..." />
  if (isError) return <ErrorState message={(error as Error).message} onRetry={refetch} />

  return (
    <div>
      <PageHeader
        icon={Users}
        title={
          <>
            Usuarios <span className="font-mono text-text-secondary">({data.total})</span>
          </>
        }
        description="Usuarios monitoreados con nivel de riesgo sugerido, acción y cobertura de score."
      />

      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <span className="text-xs font-medium uppercase tracking-wide text-text-muted">
          {items.length} de {data.total} usuarios
        </span>
        <label className="flex items-center gap-2 rounded-md border border-border bg-surface px-2.5 py-1.5 text-sm text-text-secondary transition-colors hover:border-border-strong">
          <Filter className="h-3.5 w-3.5" />
          <select
            value={filtro ?? 'todos'}
            onChange={(e) => setFiltro(e.target.value as FiltroNivel)}
            className="bg-transparent text-sm text-text focus:outline-none"
          >
            <option value="todos">Todos los niveles</option>
            {NIVEL_ORDEN.map((nivel) => (
              <option key={nivel} value={nivel}>
                {nivel}
              </option>
            ))}
          </select>
        </label>
      </div>

      <RecentActivityPanel />

      <div className="mt-4">
        <TableShell>
          <table className="w-full min-w-[560px] border-collapse text-left text-sm">
            <thead className="bg-surface-hover text-text-secondary">
              <tr>
                <th className="border-b border-border px-4 py-2.5 text-xs font-semibold uppercase tracking-wide">UID</th>
                <th className="border-b border-border px-4 py-2.5 text-xs font-semibold uppercase tracking-wide">Nivel</th>
                <th className="border-b border-border px-4 py-2.5 text-xs font-semibold uppercase tracking-wide">Aprendizaje</th>
                <th className="border-b border-border px-4 py-2.5 text-xs font-semibold uppercase tracking-wide">Acción</th>
                <th className="border-b border-border px-4 py-2.5 text-xs font-semibold uppercase tracking-wide">Cobertura</th>
                <th className="border-b border-border px-4 py-2.5 text-xs font-semibold uppercase tracking-wide">Última actividad</th>
              </tr>
            </thead>
            <tbody>
              {items.map((u) => (
                <tr
                  key={u.uid}
                  className={`border-b border-border bg-surface transition-colors last:border-b-0 hover:bg-surface-hover ${ROW_ACCENT[u.nivel_sugerido ?? ''] ?? 'border-l-2 border-l-transparent'} ${rowPulse(u.uid, u.nivel_sugerido)}`}
                >
                  <td className="px-4 py-2.5 font-mono">
                    <Link to={`/usuarios/${encodeURIComponent(u.uid)}`} className="text-text hover:text-brand hover:underline">
                      {u.uid}
                    </Link>
                  </td>
                  <td className="px-4 py-2.5">
                    <RiskBadge nivel={u.nivel_sugerido} />
                  </td>
                  <td className="px-4 py-2.5">
                    <LearningProgressBadge enAprendizaje={u.en_aprendizaje} totalEvents={u.total_events} umbral={u.umbral_aprendizaje} />
                  </td>
                  <td className="px-4 py-2.5 text-text-secondary">{u.accion_sugerida ?? '—'}</td>
                  <td className="px-4 py-2.5">
                    <CoverageBadge cobertura={u.cobertura} />
                  </td>
                  <td className="px-4 py-2.5 font-mono text-text-secondary">{u.ultima_actividad ?? '—'}</td>
                </tr>
              ))}
              {items.length === 0 && (
                <EmptyRow colSpan={6} icon={Users} message="No hay usuarios para este filtro." />
              )}
            </tbody>
          </table>
        </TableShell>
      </div>
    </div>
  )
}

export default UsersListPage
