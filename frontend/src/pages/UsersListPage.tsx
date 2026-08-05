import { useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { useUsersList } from '../hooks/useUsersList'
import RiskBadge from '../components/RiskBadge'
import CoverageBadge from '../components/CoverageBadge'
import LoadingState from '../components/LoadingState'
import ErrorState from '../components/ErrorState'
import RecentActivityPanel from '../components/RecentActivityPanel'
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
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-lg font-semibold text-text">
          Usuarios <span className="font-mono text-text-secondary">({data.total})</span>
        </h1>
        <select
          value={filtro ?? 'todos'}
          onChange={(e) => setFiltro(e.target.value as FiltroNivel)}
          className="rounded-md border border-border bg-surface px-2 py-1.5 text-sm text-text transition-colors hover:border-border-strong"
        >
          <option value="todos">Todos los niveles</option>
          {NIVEL_ORDEN.map((nivel) => (
            <option key={nivel} value={nivel}>
              {nivel}
            </option>
          ))}
        </select>
      </div>

      <RecentActivityPanel />

      <div className="overflow-x-auto rounded-md border border-border">
        <table className="w-full min-w-[560px] border-collapse text-left text-sm">
          <thead className="bg-surface text-text-secondary">
            <tr>
              <th className="border-b border-border px-3 py-2 font-medium">UID</th>
              <th className="border-b border-border px-3 py-2 font-medium">Nivel</th>
              <th className="border-b border-border px-3 py-2 font-medium">Acción</th>
              <th className="border-b border-border px-3 py-2 font-medium">Cobertura</th>
              <th className="border-b border-border px-3 py-2 font-medium">Última actividad</th>
            </tr>
          </thead>
          <tbody>
            {items.map((u) => (
              <tr
                key={u.uid}
                className={`border-b border-border bg-surface transition-colors last:border-b-0 hover:bg-surface-hover ${ROW_ACCENT[u.nivel_sugerido ?? ''] ?? 'border-l-2 border-l-transparent'} ${rowPulse(u.uid, u.nivel_sugerido)}`}
              >
                <td className="px-3 py-2 font-mono">
                  <Link to={`/usuarios/${encodeURIComponent(u.uid)}`} className="text-text hover:text-brand hover:underline">
                    {u.uid}
                  </Link>
                </td>
                <td className="px-3 py-2">
                  <RiskBadge nivel={u.nivel_sugerido} />
                </td>
                <td className="px-3 py-2 text-text-secondary">{u.accion_sugerida ?? '—'}</td>
                <td className="px-3 py-2">
                  <CoverageBadge cobertura={u.cobertura} />
                </td>
                <td className="px-3 py-2 font-mono text-text-secondary">{u.ultima_actividad ?? '—'}</td>
              </tr>
            ))}
            {items.length === 0 && (
              <tr>
                <td colSpan={5} className="px-3 py-6 text-center text-text-muted">
                  No hay usuarios para este filtro.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  )
}

export default UsersListPage
