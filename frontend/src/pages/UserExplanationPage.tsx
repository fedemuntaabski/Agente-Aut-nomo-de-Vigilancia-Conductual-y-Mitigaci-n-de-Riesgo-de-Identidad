import { Link, useParams } from 'react-router-dom'
import { ArrowLeft, Info, LineChart, Lightbulb } from 'lucide-react'
import { useUserScore } from '../hooks/useUserScore'
import { useUserEventosRecientes } from '../hooks/useUserEventosRecientes'
import { useUmbrales } from '../hooks/useUmbrales'
import { featureFrase } from '../lib/featureLabels'
import { formatFechaHora } from '../lib/formatFecha'
import EventRiskTimeline from '../components/EventRiskTimeline'
import RiskBadge from '../components/RiskBadge'
import CoverageBadge from '../components/CoverageBadge'
import LearningProgressBadge from '../components/LearningProgressBadge'
import LoadingState from '../components/LoadingState'
import ErrorState from '../components/ErrorState'
import Card from '../components/Card'
import type { Cobertura } from '../types'

// La explicacion (XAI) sale solo de IsolationForest; el LSTM no tiene.
const AVISO_COBERTURA: Record<Cobertura, string> = {
  completa:
    'El score combina dos modelos: uno mira el comportamiento del día y otro la secuencia de eventos. ' +
    'Esta explicación cubre solo el primero; el modelo de secuencias no ofrece explicación.',
  parcial:
    'En calibración: todavía no hay eventos suficientes para el modelo de secuencias, así que el score ' +
    'usa solo el modelo de comportamiento del día.',
  sin_score: 'Todavía no hay score para este usuario.',
}

function UserExplanationPage() {
  const { uid = '' } = useParams<{ uid: string }>()
  const { data, isPending, isError, error, refetch } = useUserScore(uid)
  const eventos = useUserEventosRecientes(uid)
  const umbrales = useUmbrales()

  if (isPending) return <LoadingState label="Cargando score..." />
  if (isError) return <ErrorState message={(error as Error).message} onRetry={refetch} />

  const items = eventos.data?.items ?? []
  const explicacion = data.explicacion ?? []

  return (
    <div>
      <Link
        to={`/usuarios/${encodeURIComponent(uid)}`}
        className="inline-flex items-center gap-1 text-sm text-text-secondary hover:text-brand hover:underline"
      >
        <ArrowLeft className="h-4 w-4" />
        Volver al detalle
      </Link>
      <h1 className="page-title mb-1 mt-2 text-text">Por qué pasó esto</h1>
      <div className="mb-4 flex flex-wrap items-center gap-2">
        <span className="font-mono text-sm text-text">{data.uid}</span>
        <RiskBadge nivel={data.nivel_sugerido} />
        <CoverageBadge cobertura={data.cobertura} />
        <LearningProgressBadge
          enAprendizaje={data.en_aprendizaje}
          totalEvents={data.total_events}
          umbral={data.umbral_aprendizaje}
        />
      </div>

      <Card>
        <h2 className="section-title mb-2 flex items-center gap-1.5 text-text">
          <LineChart className="h-4 w-4 text-text-secondary" />
          Cómo evolucionó el riesgo
        </h2>
        <p className="mb-3 text-xs text-text-muted">
          Últimos {items.length} eventos evaluados (la API guarda una cantidad acotada, configurable). Las
          franjas de color son los niveles de riesgo vigentes.
        </p>
        {eventos.isError ? (
          <ErrorState message={(eventos.error as Error).message} onRetry={eventos.refetch} />
        ) : items.length > 0 ? (
          <EventRiskTimeline eventos={items} umbrales={umbrales.data} />
        ) : (
          <p className="text-sm text-text-muted">{eventos.isPending ? 'Cargando...' : 'Sin eventos registrados.'}</p>
        )}
      </Card>

      <Card className="mt-6">
        <h2 className="section-title mb-2 flex items-center gap-1.5 text-text">
          <Lightbulb className="h-4 w-4 text-text-secondary" />
          Por qué
        </h2>
        {explicacion.length > 0 ? (
          <ul className="space-y-2">
            {explicacion.map((c) => (
              <li key={c.feature} className="text-sm text-text">
                {featureFrase(c)}
                <span className="ml-2 font-mono text-xs text-text-muted">z = {c.z_score.toFixed(1)}</span>
              </li>
            ))}
          </ul>
        ) : (
          <p className="text-sm text-text-secondary">
            Ningún indicador se desvió lo suficiente del comportamiento típico en el último evento.
          </p>
        )}
        <p className="mt-3 text-xs text-text-muted">
          Explicación del último evento. Compara con el comportamiento típico aprendido por el modelo, no con el
          historial propio de este usuario.
        </p>
        <p className="mt-3 flex items-start gap-1.5 rounded-md border border-border bg-surface-hover px-3 py-2 text-xs text-text-secondary">
          <Info className="mt-0.5 h-3.5 w-3.5 shrink-0" />
          {AVISO_COBERTURA[data.cobertura]}
        </p>
      </Card>

      <Card className="mt-6">
        <h2 className="section-title mb-2 text-text">Acción</h2>
        <p className="text-sm text-text">Acción sugerida por el PDP: {data.accion_sugerida}</p>
        {data.last_confirmacion_accion_id && (
          <p className="mt-2 text-xs text-text-muted">
            Último resultado informado por el agente (no verificado por la API): {data.last_confirmacion_accion_id} —{' '}
            {data.last_confirmacion_estado ?? '—'}
            {data.last_confirmacion_timestamp ? ` (${formatFechaHora(data.last_confirmacion_timestamp)})` : ''}
          </p>
        )}
      </Card>
    </div>
  )
}

export default UserExplanationPage
