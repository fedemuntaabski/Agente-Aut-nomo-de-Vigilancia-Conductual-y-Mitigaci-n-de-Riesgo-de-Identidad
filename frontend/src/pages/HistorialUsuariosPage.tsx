import { Link } from 'react-router-dom'
import { History } from 'lucide-react'
import { useUsuariosHistorial } from '../hooks/useUsuariosHistorial'
import LoadingState from '../components/LoadingState'
import ErrorState from '../components/ErrorState'
import PageHeader from '../components/PageHeader'

function HistorialUsuariosPage() {
  const { data, isPending, isError, error, refetch } = useUsuariosHistorial()

  if (isPending) return <LoadingState label="Cargando usuarios con historial..." />
  if (isError) return <ErrorState message={(error as Error).message} onRetry={refetch} />
  if (!data.postgres_ok) {
    return (
      <ErrorState
        message="El historial no está disponible en este momento: no se pudo consultar."
        onRetry={refetch}
      />
    )
  }

  return (
    <div>
      <PageHeader
        icon={History}
        title={
          <>
            Usuarios con historial <span className="font-mono text-text-secondary">({data.total})</span>
          </>
        }
        description="Usuarios con historial diario cerrado. Puede diferir del listado principal: un usuario reiniciado conserva su historial acá."
      />

      {/* GET /usuarios-historial solo trae el uid: grilla de links en vez de
          una tabla de una columna. */}
      {data.items.length === 0 ? (
        <div className="flex flex-col items-center gap-2 rounded-md border border-border bg-surface py-10 text-text-muted">
          <History className="h-5 w-5" />
          <span className="text-sm">No hay usuarios con historial.</span>
        </div>
      ) : (
        <ul className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
          {data.items.map((u) => (
            <li key={u.uid}>
              <Link
                to={`/usuarios/${encodeURIComponent(u.uid)}`}
                className="flex items-center gap-2 rounded-md border border-border bg-surface px-3 py-2 font-mono text-sm text-text shadow-card-sm transition-colors hover:border-brand hover:text-brand"
              >
                <History className="h-3.5 w-3.5 shrink-0 text-text-muted" />
                <span className="truncate" title={u.uid}>
                  {u.uid}
                </span>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

export default HistorialUsuariosPage
