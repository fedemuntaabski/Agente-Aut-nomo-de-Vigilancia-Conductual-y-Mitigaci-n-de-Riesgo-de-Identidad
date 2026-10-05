import { useHealth } from '../hooks/useHealth'
import HealthArtifactList from '../components/HealthArtifactList'
import LoadingState from '../components/LoadingState'
import ErrorState from '../components/ErrorState'
import Card from '../components/Card'
import StatusPill from '../components/StatusPill'

function SystemHealthPage() {
  const { data, isPending, isError, error, refetch } = useHealth()

  if (isPending) return <LoadingState label="Consultando estado del sistema..." />
  if (isError) return <ErrorState message={(error as Error).message} onRetry={refetch} />

  return (
    <div>
      <div className="mb-4 flex flex-wrap items-center gap-3">
        <h1 className="page-title text-text">Estado del sistema</h1>
        <StatusPill
          ok={data.status === 'healthy'}
          label={{ ok: 'Saludable', fail: 'Degradado' }}
        />
      </div>

      <div className="mb-6 grid grid-cols-1 gap-3 sm:grid-cols-3">
        <Card className="p-3">
          <p className="mb-1.5 text-xs text-text-muted">Artefactos cargados</p>
          <StatusPill ok={data.artefactos_cargados} label={{ ok: 'Sí', fail: 'No' }} />
        </Card>
        <Card className="p-3">
          <p className="mb-1.5 text-xs text-text-muted">Estado en vivo</p>
          <StatusPill
            ok={data.redis_ok}
            label={{ ok: data.redis_modo === 'fake' ? 'OK (modo de prueba)' : 'OK', fail: 'Caído' }}
          />
        </Card>
        <Card className="p-3">
          <p className="mb-1.5 text-xs text-text-muted">Historial</p>
          <StatusPill
            ok={!data.postgres_configurado ? null : (data.postgres_ok ?? null)}
            label={{ ok: 'OK', fail: 'Caído', neutral: 'No configurado' }}
          />
        </Card>
      </div>

      <HealthArtifactList detalle={data.detalle} />
    </div>
  )
}

export default SystemHealthPage
