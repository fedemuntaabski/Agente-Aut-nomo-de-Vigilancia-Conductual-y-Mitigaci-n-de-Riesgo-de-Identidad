import { Link, useParams } from 'react-router-dom'
import { ArrowLeft } from 'lucide-react'
import { useUserScore } from '../hooks/useUserScore'
import { useUserHistorial } from '../hooks/useUserHistorial'
import UserScoreCard from '../components/UserScoreCard'
import RiskTimeline from '../components/RiskTimeline'
import LoadingState from '../components/LoadingState'
import ErrorState from '../components/ErrorState'

function UserDetailPage() {
  const { uid = '' } = useParams<{ uid: string }>()
  const { data, isPending, isError, error, refetch } = useUserScore(uid)
  const historial = useUserHistorial(uid)

  if (isPending) return <LoadingState label="Cargando score..." />
  if (isError) return <ErrorState message={(error as Error).message} onRetry={refetch} />

  const historialPoints = (historial.data?.items ?? [])
    .filter((item): item is typeof item & { risk_score_hibrido: number } => item.risk_score_hibrido !== null)
    .map((item) => ({ fecha: item.fecha, risk_score_hibrido: item.risk_score_hibrido }))
    .reverse() // backend devuelve mas reciente primero; el grafico se lee cronologicamente

  const timelineData =
    historialPoints.length > 0
      ? historialPoints
      : data.risk_score_hibrido !== null
        ? [{ fecha: 'Actual', risk_score_hibrido: data.risk_score_hibrido }]
        : []

  return (
    <div>
      <Link to="/" className="inline-flex items-center gap-1 text-sm text-text-secondary hover:text-brand hover:underline">
        <ArrowLeft className="h-4 w-4" />
        Volver al listado
      </Link>
      <h1 className="mb-4 mt-2 text-lg font-semibold text-text">Detalle de usuario</h1>

      <UserScoreCard
        uid={data.uid}
        riskScore={data.risk_score_hibrido}
        nivel={data.nivel_sugerido}
        cobertura={data.cobertura}
        accionSugerida={data.accion_sugerida}
        explicacion={data.explicacion}
      />

      <div className="mt-6 rounded-md border border-border bg-surface p-4">
        <h2 className="mb-2 text-sm font-medium text-text">Histórico de score</h2>
        <p className="mb-3 text-xs text-text-muted">
          El punto de hoy es provisional (día aún no cerrado); el histórico incluye solo días ya
          cerrados.
        </p>
        {timelineData.length > 0 ? (
          <RiskTimeline data={timelineData} />
        ) : (
          <p className="text-sm text-text-muted">Sin score disponible para graficar.</p>
        )}
      </div>
    </div>
  )
}

export default UserDetailPage
