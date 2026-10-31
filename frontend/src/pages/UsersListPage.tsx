import { useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { Filter, Info, Users } from 'lucide-react'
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
import { useNivelOrden } from '../hooks/useNivelOrden'
import { useUmbrales } from '../hooks/useUmbrales'
import { formatScore, franjaDeScore, nivelLabel, nivelPeso, nivelRowAccentClassName } from '../lib/nivelDisplay'
import { formatFechaHora } from '../lib/formatFecha'
import type { Nivel } from '../types'

type FiltroNivel = Nivel | 'todos'

/** Score con aviso cuando cae en otra franja que el nivel informado (el nivel
 * se fijo con la regla de piso o con los umbrales del momento del evento). */
function ScoreCelda({ score, nivel, franja }: { score: number | null; nivel: string | null; franja: string | undefined }) {
  if (score === null) return <>—</>
  const desfasado = franja !== undefined && franja !== nivel
  const aviso = desfasado
    ? `Con los umbrales vigentes este puntaje cae en ${nivelLabel(franja)}. El nivel ${nivelLabel(nivel)} lo decidió la API ` +
      'al llegar el último evento, con la regla de piso o con los umbrales de ese momento. Ver "¿Por qué este nivel?" en el detalle.'
    : undefined
  return (
    <span className="inline-flex items-center gap-1" title={aviso}>
      {formatScore(score)}
      {desfasado && <Info className="h-3.5 w-3.5 text-text-muted" aria-label={aviso} />}
    </span>
  )
}

function UsersListPage() {
  const [filtro, setFiltro] = useState<FiltroNivel>('todos')
  const { data, isPending, isError, error, refetch } = useUsersList({ limit: 100, offset: 0 })
  const rowPulse = useRowPulse()
  const nivelOrden = useNivelOrden()
  const umbrales = useUmbrales()

  const items = useMemo(() => {
    if (!data) return []
    const filtered = filtro === 'todos' ? data.items : data.items.filter((u) => u.nivel_sugerido === filtro)
    return [...filtered].sort(
      (a, b) =>
        nivelPeso(a.nivel_sugerido, nivelOrden) - nivelPeso(b.nivel_sugerido, nivelOrden) ||
        Number(b.en_cola ?? false) - Number(a.en_cola ?? false),
    )
  }, [data, filtro, nivelOrden])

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
            {nivelOrden.map((nivel) => (
              <option key={nivel} value={nivel}>
                {nivelLabel(nivel)}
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
                <th className="border-b border-border px-4 py-2.5 text-xs font-semibold uppercase tracking-wide">Score</th>
                <th className="border-b border-border px-4 py-2.5 text-xs font-semibold uppercase tracking-wide">Cola</th>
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
                  className={`border-b border-border bg-surface transition-colors last:border-b-0 hover:bg-surface-hover ${nivelRowAccentClassName(u.nivel_sugerido, nivelOrden)} ${rowPulse(u.uid, u.nivel_sugerido)}`}
                >
                  <td className="px-4 py-2.5 font-mono">
                    <Link to={`/usuarios/${encodeURIComponent(u.uid)}`} className="text-text hover:text-brand hover:underline">
                      {u.uid}
                    </Link>
                  </td>
                  <td className="px-4 py-2.5">
                    <RiskBadge nivel={u.nivel_sugerido} />
                  </td>
                  <td className="px-4 py-2.5 font-mono">
                    <ScoreCelda score={u.risk_score_hibrido} nivel={u.nivel_sugerido} franja={franjaDeScore(u.risk_score_hibrido, umbrales.data)} />
                  </td>
                  <td className="px-4 py-2.5 text-xs text-text-secondary" title={u.cola_clases?.join(', ') || undefined}>
                    {u.en_cola ? `En cola (${u.cola_clases?.length ?? 0} clases)` : '—'}
                  </td>
                  <td className="px-4 py-2.5">
                    <LearningProgressBadge enAprendizaje={u.en_aprendizaje} totalEvents={u.total_events} umbral={u.umbral_aprendizaje} />
                  </td>
                  <td className="px-4 py-2.5 text-xs leading-snug text-text-secondary" title={u.accion_sugerida ?? undefined}>
                    {u.accion_sugerida ?? '—'}
                  </td>
                  <td className="px-4 py-2.5">
                    <CoverageBadge cobertura={u.cobertura} />
                  </td>
                  <td className="px-4 py-2.5 font-mono text-text-secondary">
                    {formatFechaHora(u.ultima_actividad)}
                    {u.sin_reportar && u.segundos_sin_eventos != null && (
                      <span
                        title="La API no recibe eventos de este agente hace tiempo: agente apagado o usuario sin actividad"
                        className="ml-2 inline-flex items-center rounded-full border border-border px-2 py-0.5 font-sans text-xs text-text-muted"
                      >
                        Sin reportar hace {Math.floor(u.segundos_sin_eventos / 60)} min
                      </span>
                    )}
                  </td>
                </tr>
              ))}
              {items.length === 0 && (
                <EmptyRow colSpan={8} icon={Users} message="No hay usuarios para este filtro." />
              )}
            </tbody>
          </table>
        </TableShell>
      </div>
    </div>
  )
}

export default UsersListPage
