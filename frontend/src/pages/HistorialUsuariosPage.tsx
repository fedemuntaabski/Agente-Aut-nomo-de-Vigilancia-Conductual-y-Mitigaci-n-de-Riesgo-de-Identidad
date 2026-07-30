import { Link } from 'react-router-dom'
import { useUsuariosHistorial } from '../hooks/useUsuariosHistorial'
import LoadingState from '../components/LoadingState'
import ErrorState from '../components/ErrorState'

function HistorialUsuariosPage() {
  const { data, isPending, isError, error, refetch } = useUsuariosHistorial()

  if (isPending) return <LoadingState label="Cargando usuarios con historial..." />
  if (isError) return <ErrorState message={(error as Error).message} onRetry={refetch} />
  if (!data.postgres_ok) {
    return (
      <ErrorState
        message="Postgres no disponible: no se pudo consultar el historial."
        onRetry={refetch}
      />
    )
  }

  return (
    <div>
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-lg font-semibold text-text">
          Usuarios con historial <span className="font-mono text-text-secondary">({data.total})</span>
        </h1>
      </div>

      <p className="mb-4 text-sm text-text-secondary">
        uids con historial diario cerrado en Postgres. Puede diferir del listado
        operacional (Redis): un uid reseteado conserva su historial acá.
      </p>

      <div className="overflow-x-auto rounded-md border border-border">
        <table className="w-full min-w-[360px] border-collapse text-left text-sm">
          <thead className="bg-surface text-text-secondary">
            <tr>
              <th className="border-b border-border px-3 py-2 font-medium">UID</th>
            </tr>
          </thead>
          <tbody>
            {data.items.map((u) => (
              <tr
                key={u.uid}
                className="border-b border-border bg-surface transition-colors last:border-b-0 hover:bg-surface-hover"
              >
                <td className="px-3 py-2 font-mono">
                  <Link to={`/usuarios/${encodeURIComponent(u.uid)}`} className="text-text hover:text-brand hover:underline">
                    {u.uid}
                  </Link>
                </td>
              </tr>
            ))}
            {data.items.length === 0 && (
              <tr>
                <td className="px-3 py-6 text-center text-text-muted">
                  No hay usuarios con historial en Postgres.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  )
}

export default HistorialUsuariosPage
