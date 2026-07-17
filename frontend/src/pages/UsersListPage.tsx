import { useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { useUsersList } from '../hooks/useUsersList'
import RiskBadge from '../components/RiskBadge'
import CoverageBadge from '../components/CoverageBadge'
import LoadingState from '../components/LoadingState'
import ErrorState from '../components/ErrorState'
import { NIVEL_ORDEN } from '../types/schemas'
import type { Nivel } from '../types'

const NIVEL_PESO: Record<string, number> = { critico: 0, alto: 1, medio: 2, bajo: 3 }

type FiltroNivel = Nivel | 'todos'

function UsersListPage() {
  const [filtro, setFiltro] = useState<FiltroNivel>('todos')
  const { data, isPending, isError, error, refetch } = useUsersList({ limit: 100, offset: 0 })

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
      <div className="mb-4 flex items-center justify-between">
        <h1 className="text-lg font-semibold text-slate-900">Usuarios ({data.total})</h1>
        <select
          value={filtro ?? 'todos'}
          onChange={(e) => setFiltro(e.target.value as FiltroNivel)}
          className="rounded-md border border-slate-300 px-2 py-1 text-sm"
        >
          <option value="todos">Todos los niveles</option>
          {NIVEL_ORDEN.map((nivel) => (
            <option key={nivel} value={nivel}>
              {nivel}
            </option>
          ))}
        </select>
      </div>

      <table className="w-full border-collapse overflow-hidden rounded-md border border-slate-200 text-left text-sm">
        <thead className="bg-slate-50 text-slate-500">
          <tr>
            <th className="px-3 py-2">UID</th>
            <th className="px-3 py-2">Nivel</th>
            <th className="px-3 py-2">Cobertura</th>
            <th className="px-3 py-2">Última actividad</th>
          </tr>
        </thead>
        <tbody>
          {items.map((u) => (
            <tr key={u.uid} className="border-t border-slate-100 hover:bg-slate-50">
              <td className="px-3 py-2">
                <Link to={`/usuarios/${encodeURIComponent(u.uid)}`} className="text-slate-900 hover:underline">
                  {u.uid}
                </Link>
              </td>
              <td className="px-3 py-2">
                <RiskBadge nivel={u.nivel_sugerido} />
              </td>
              <td className="px-3 py-2">
                <CoverageBadge cobertura={u.cobertura} />
              </td>
              <td className="px-3 py-2 text-slate-500">{u.ultima_actividad ?? '—'}</td>
            </tr>
          ))}
          {items.length === 0 && (
            <tr>
              <td colSpan={4} className="px-3 py-6 text-center text-slate-400">
                No hay usuarios para este filtro.
              </td>
            </tr>
          )}
        </tbody>
      </table>
    </div>
  )
}

export default UsersListPage
