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
      <div className="mb-4 flex items-center gap-3">
        <h1 className="text-lg font-semibold text-slate-900">Estado del sistema</h1>
        <span
          className={`rounded-full px-2 py-1 text-xs font-medium ${
            data.status === 'healthy' ? 'bg-green-100 text-green-800' : 'bg-red-100 text-red-800'
          }`}
        >
          {data.status}
        </span>
      </div>

      <div className="mb-4 flex gap-6 text-sm">
        <span>
          Artefactos cargados:{' '}
          <strong className={data.artefactos_cargados ? 'text-green-700' : 'text-red-700'}>
            {data.artefactos_cargados ? 'Sí' : 'No'}
          </strong>
        </span>
        <span>
          Redis:{' '}
          <strong className={data.redis_ok ? 'text-green-700' : 'text-red-700'}>
            {data.redis_ok ? 'OK' : 'Caído'}
          </strong>
        </span>
      </div>

      <HealthArtifactList detalle={data.detalle} />
    </div>
  )
}

export default SystemHealthPage
