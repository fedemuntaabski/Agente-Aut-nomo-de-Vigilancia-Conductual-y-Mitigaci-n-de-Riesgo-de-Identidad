import { Link, useNavigate, useParams } from 'react-router-dom'
import { ArrowLeft, Trash2, History, Activity, Lightbulb } from 'lucide-react'
import { useUserScore } from '../hooks/useUserScore'
import { useUserHistorial } from '../hooks/useUserHistorial'
import { useUserEventosRecientes } from '../hooks/useUserEventosRecientes'
// DEMO/DEV-ONLY: ver comentario en hooks/useDeleteUsuario.ts. Sacar este
// import junto con el resto de esta feature antes de producto final.
import { useDeleteUsuario } from '../hooks/useDeleteUsuario'
import { getDashboardRole } from '../lib/dashboardAuth'
import { accionLabel, featureFrase, tipoEventoLabel } from '../lib/featureLabels'
import { formatFecha, formatFechaHora } from '../lib/formatFecha'
import { formatScore } from '../lib/nivelDisplay'
import UserScoreCard from '../components/UserScoreCard'
import RiskTimeline from '../components/RiskTimeline'
import RiskBadge from '../components/RiskBadge'
import LoadingState from '../components/LoadingState'
import ErrorState from '../components/ErrorState'
import Card from '../components/Card'
import TableShell from '../components/TableShell'
import EmptyRow from '../components/EmptyRow'

function UserDetailPage() {
  const { uid = '' } = useParams<{ uid: string }>()
  const navigate = useNavigate()
  const { data, isPending, isError, error, refetch } = useUserScore(uid)
  const historial = useUserHistorial(uid)
  const eventosRecientes = useUserEventosRecientes(uid)
  // DEMO/DEV-ONLY: herramienta de limpieza de datos de prueba, no es una
  // feature de producto. Sacar este hook y el botón de abajo antes de
  // producto final (ver routes.py: DELETE /usuarios/{uid}).
  const deleteUsuario = useDeleteUsuario(uid)
  const isOperador = getDashboardRole() === 'operador'

  function handleDelete() {
    if (!window.confirm(`¿Borrar todos los datos de "${uid}" (estado actual e historial)? No se puede deshacer.`)) {
      return
    }
    deleteUsuario.mutate(undefined, { onSuccess: () => navigate('/') })
  }

  if (isPending) return <LoadingState label="Cargando score..." />
  if (isError) return <ErrorState message={(error as Error).message} onRetry={refetch} />

  const historialPoints = (historial.data?.items ?? [])
    .filter((item): item is typeof item & { risk_score_hibrido: number } => item.risk_score_hibrido !== null)
    .map((item) => ({ fecha: item.fecha, risk_score_hibrido: item.risk_score_hibrido }))
    .reverse() // backend devuelve mas reciente primero; el grafico se lee cronologicamente

  return (
    <div>
      <div className="flex items-center justify-between">
        <Link to="/" className="inline-flex items-center gap-1 text-sm text-text-secondary hover:text-brand hover:underline">
          <ArrowLeft className="h-4 w-4" />
          Volver al listado
        </Link>
        <Link
          to={`/usuarios/${encodeURIComponent(uid)}/explicacion`}
          className="ml-auto mr-2 inline-flex items-center gap-1.5 rounded-md bg-brand px-3 py-1.5 text-sm font-medium text-white shadow-card-sm transition-colors hover:bg-brand-hover"
        >
          <Lightbulb className="h-4 w-4" />
          ¿Por qué este nivel?
        </Link>
        {/* DEMO/DEV-ONLY: botón de limpieza de datos de prueba. Sacar antes de
            producto final (ver comentario en hooks/useDeleteUsuario.ts). */}
        <button
          type="button"
          onClick={handleDelete}
          disabled={deleteUsuario.isPending || isOperador}
          title={isOperador ? 'Requiere rol admin' : undefined}
          className="inline-flex items-center gap-1 rounded-md border border-risk-critical-border px-2 py-1 text-xs text-risk-critical-text hover:bg-risk-critical-bg disabled:opacity-50"
        >
          <Trash2 className="h-3.5 w-3.5" />
          {deleteUsuario.isPending ? 'Borrando...' : 'Borrar usuario (demo)'}
        </button>
      </div>
      <h1 className="page-title mb-4 mt-2 text-text">Detalle de usuario</h1>
      {deleteUsuario.isError && (
        <p className="mb-4 text-sm text-risk-critical-text">{(deleteUsuario.error as Error).message}</p>
      )}

      <UserScoreCard
        uid={data.uid}
        riskScore={data.risk_score_hibrido}
        nivel={data.nivel_sugerido}
        cobertura={data.cobertura}
        accionSugerida={data.accion_sugerida}
        explicacion={data.explicacion}
        enAprendizaje={data.en_aprendizaje}
        totalEvents={data.total_events}
        umbralAprendizaje={data.umbral_aprendizaje}
        motivo={data.motivo}
        role={data.role}
        department={data.department}
        iamNivel={data.iam_nivel}
        iamSesionesRevocadas={data.iam_sesiones_revocadas}
        confirmacion={{
          accionId: data.last_confirmacion_accion_id,
          estado: data.last_confirmacion_estado,
          timestamp: data.last_confirmacion_timestamp,
          detalle: data.last_confirmacion_detalle,
        }}
      />

      <Card className="mt-6">
        <h2 className="section-title mb-2 flex items-center gap-1.5 text-text">
          <History className="h-4 w-4 text-text-secondary" />
          Histórico de score
        </h2>
        {historial.isError ? (
          <ErrorState message={(historial.error as Error).message} onRetry={historial.refetch} />
        ) : historialPoints.length >= 2 ? (
          <>
            <p className="mb-3 text-xs text-text-muted">
              El punto de hoy es provisional (día aún no cerrado); el histórico incluye solo días ya
              cerrados.
            </p>
            <RiskTimeline data={historialPoints} />
          </>
        ) : (
          // Con 0 o 1 dia cerrado el grafico era un recuadro grande con un punto suelto.
          <p className="text-sm text-text-secondary">
            {historialPoints.length === 1
              ? `Un solo día cerrado hasta ahora (${formatFecha(historialPoints[0].fecha)}): score ${formatScore(historialPoints[0].risk_score_hibrido)}. `
              : 'Todavía no hay días cerrados para este usuario. '}
            El gráfico aparece a partir de dos días cerrados
            {historial.isPending ? '.' : '; el score de hoy es provisional y se ve arriba.'}
          </p>
        )}
      </Card>

      <Card className="mt-6">
        <h2 className="section-title mb-2 flex items-center gap-1.5 text-text">
          <Activity className="h-4 w-4 text-text-secondary" />
          Eventos recientes
        </h2>
        <p className="mb-3 text-xs text-text-muted">
          Últimos eventos evaluados para este usuario, del más reciente al más antiguo.
          Complementa al score actual y al histórico diario de arriba.
        </p>
        {eventosRecientes.isError ? (
          <ErrorState
            message={(eventosRecientes.error as Error).message}
            onRetry={eventosRecientes.refetch}
          />
        ) : (
          <TableShell>
            <table className="w-full min-w-[560px] border-collapse text-left text-sm">
              <thead className="bg-surface-hover text-text-secondary">
                <tr>
                  <th className="border-b border-border px-3 py-2 font-medium">Fecha y hora</th>
                  <th className="border-b border-border px-3 py-2 font-medium">Tipo</th>
                  <th className="border-b border-border px-3 py-2 font-medium">Score</th>
                  <th className="border-b border-border px-3 py-2 font-medium">Nivel</th>
                  <th className="border-b border-border px-3 py-2 font-medium">Acción</th>
                  <th className="border-b border-border px-3 py-2 font-medium">Detalle</th>
                  <th className="border-b border-border px-3 py-2 font-medium">Explicación</th>
                </tr>
              </thead>
              <tbody>
                {(eventosRecientes.data?.items ?? []).map((evento, i) => (
                  <tr
                    key={`${evento.timestamp}-${i}`}
                    className="border-b border-border bg-surface last:border-b-0 hover:bg-surface-hover"
                  >
                    <td className="px-3 py-2 font-mono text-text-secondary">
                      {formatFechaHora(evento.timestamp)}
                    </td>
                    <td className="px-3 py-2 text-text-secondary first-letter:uppercase" title={evento.tipo}>
                      {tipoEventoLabel(evento.tipo)}
                    </td>
                    <td className="px-3 py-2 font-mono text-text-secondary">
                      {evento.risk_score_hibrido !== null ? formatScore(evento.risk_score_hibrido) : '—'}
                    </td>
                    <td className="px-3 py-2">
                      <RiskBadge nivel={evento.nivel_sugerido} />
                    </td>
                    <td className="px-3 py-2 text-text-secondary" title={evento.accion_id ?? undefined}>
                      {evento.accion_id ? accionLabel(evento.accion_id) : '—'}
                    </td>
                    <td className="px-3 py-2 text-text-secondary">{evento.detalle ?? '—'}</td>
                    <td className="px-3 py-2 text-xs leading-snug text-text-secondary">
                      {evento.explicacion && evento.explicacion.length > 0
                        ? evento.explicacion.map((c) => featureFrase(c)).join(' · ')
                        : '—'}
                    </td>
                  </tr>
                ))}
                {(eventosRecientes.data?.items ?? []).length === 0 && (
                  <EmptyRow
                    colSpan={7}
                    icon={Activity}
                    message={eventosRecientes.isPending ? 'Cargando...' : 'Sin eventos registrados.'}
                  />
                )}
              </tbody>
            </table>
          </TableShell>
        )}
      </Card>
    </div>
  )
}

export default UserDetailPage
