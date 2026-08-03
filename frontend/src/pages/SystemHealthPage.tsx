import { CheckCircle2, XCircle } from 'lucide-react'
import { useHealth } from '../hooks/useHealth'
import HealthArtifactList from '../components/HealthArtifactList'
import LoadingState from '../components/LoadingState'
import ErrorState from '../components/ErrorState'

function SystemHealthPage() {
  const { data, isPending, isError, error, refetch } = useHealth()

  if (isPending) return <LoadingState label="Consultando estado del sistema..." />
  if (isError) return <ErrorState message={(error as Error).message} onRetry={refetch} />

  return (
    <div>
      <div className="mb-4 flex flex-wrap items-center gap-3">
        <h1 className="text-lg font-semibold text-text">Estado del sistema</h1>
        <span
          className={`inline-flex items-center gap-1 rounded-full border px-2 py-1 text-xs font-medium ${
            data.status === 'healthy'
              ? 'border-risk-low-border bg-risk-low-bg text-risk-low-text'
              : 'border-risk-critical-border bg-risk-critical-bg text-risk-critical-text'
          }`}
        >
          {data.status === 'healthy' ? <CheckCircle2 className="h-3.5 w-3.5" /> : <XCircle className="h-3.5 w-3.5" />}
          {data.status}
        </span>
      </div>

      <div className="mb-4 flex flex-wrap gap-6 text-sm text-text-secondary">
        <span className="inline-flex items-center gap-1.5">
          Artefactos cargados:
          <strong className={`inline-flex items-center gap-1 font-mono ${data.artefactos_cargados ? 'text-risk-low-text' : 'text-risk-critical-text'}`}>
            {data.artefactos_cargados ? <CheckCircle2 className="h-4 w-4" /> : <XCircle className="h-4 w-4" />}
            {data.artefactos_cargados ? 'Sí' : 'No'}
          </strong>
        </span>
        <span className="inline-flex items-center gap-1.5">
          Redis:
          <strong className={`inline-flex items-center gap-1 font-mono ${data.redis_ok ? 'text-risk-low-text' : 'text-risk-critical-text'}`}>
            {data.redis_ok ? <CheckCircle2 className="h-4 w-4" /> : <XCircle className="h-4 w-4" />}
            {data.redis_ok ? (data.redis_modo === 'fake' ? 'OK (modo fake)' : 'OK') : 'Caído'}
          </strong>
        </span>
        <span className="inline-flex items-center gap-1.5">
          Postgres:
          <strong
            className={`inline-flex items-center gap-1 font-mono ${
              !data.postgres_configurado
                ? 'text-text-secondary'
                : data.postgres_ok
                  ? 'text-risk-low-text'
                  : 'text-risk-critical-text'
            }`}
          >
            {!data.postgres_configurado ? null : data.postgres_ok ? (
              <CheckCircle2 className="h-4 w-4" />
            ) : (
              <XCircle className="h-4 w-4" />
            )}
            {!data.postgres_configurado ? 'No configurado (dev)' : data.postgres_ok ? 'OK' : 'Caído'}
          </strong>
        </span>
      </div>

      <HealthArtifactList detalle={data.detalle} />
    </div>
  )
}

export default SystemHealthPage
