import { Link, useParams } from 'react-router-dom'
import { ArrowLeft } from 'lucide-react'
import { useUserScore } from '../hooks/useUserScore'
import UserScoreCard from '../components/UserScoreCard'
import RiskTimeline from '../components/RiskTimeline'
import LoadingState from '../components/LoadingState'
import ErrorState from '../components/ErrorState'

function UserDetailPage() {
  const { uid = '' } = useParams<{ uid: string }>()
  const { data, isPending, isError, error, refetch } = useUserScore(uid)

  if (isPending) return <LoadingState label="Cargando score..." />
  if (isError) return <ErrorState message={(error as Error).message} onRetry={refetch} />

  const timelineData =
    data.risk_score_hibrido !== null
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
      />

      <div className="mt-6 rounded-md border border-border bg-surface p-4">
        <h2 className="mb-2 text-sm font-medium text-text">Histórico de score</h2>
        <p className="mb-3 text-xs text-text-muted">
          Histórico no disponible en esta versión de la API — el motor de scoring (Fase 7) solo
          persiste el último snapshot por usuario. Se muestra el punto actual.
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
