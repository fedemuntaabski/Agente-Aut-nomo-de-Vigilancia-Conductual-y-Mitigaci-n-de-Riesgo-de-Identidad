import { useUmbrales } from '../hooks/useUmbrales'
import { useAcciones } from '../hooks/useAcciones'
import { useReentrenamiento } from '../hooks/useReentrenamiento'
import { useNotificaciones } from '../hooks/useNotificaciones'
import ThresholdsForm from '../components/ThresholdsForm'
import AccionesForm from '../components/AccionesForm'
import RetrainingPeriodForm from '../components/RetrainingPeriodForm'
import NotificacionesForm from '../components/NotificacionesForm'
import LoadingState from '../components/LoadingState'
import ErrorState from '../components/ErrorState'
import { ApiError } from '../api/client'

function ThresholdsConfigPage() {
  const { data, isPending, isError, error, refetch, save } = useUmbrales()
  const acciones = useAcciones()
  const reentrenamiento = useReentrenamiento()
  const notificaciones = useNotificaciones()

  // Login desconectado (pospuesto) -> no hay gate ni rol que reaccionar a un 401/403
  // de sesión. El único fallo real posible en un PUT admin-only es 403 por falta o
  // desajuste de VITE_SCORING_ADMIN_KEY (ver dashboardAuth.ts); se traduce a un
  // mensaje accionable que el form hijo ya sabe mostrar en su propio bloque de error.
  async function guardedSave<T>(mutate: () => Promise<T>): Promise<void> {
    try {
      await mutate()
    } catch (err) {
      if (err instanceof ApiError && err.status === 403) {
        throw new Error(
          'Falta configurar VITE_SCORING_ADMIN_KEY en frontend/.env, o no coincide con SCORING_ADMIN_KEY del backend.',
        )
      }
      throw err
    }
  }

  if (isPending) return <LoadingState label="Cargando umbrales..." />
  if (isError) return <ErrorState message={(error as Error).message} onRetry={refetch} />

  return (
    <div>
      <h1 className="mb-4 text-lg font-semibold text-text">Configuración de umbrales</h1>
      <ThresholdsForm
        initial={data}
        onSave={(config) => guardedSave(() => save.mutateAsync(config))}
      />

      <div className="mt-6 rounded-md border border-border bg-surface p-4">
        <h2 className="mb-2 text-sm font-medium text-text">Acción por nivel</h2>
        {acciones.data ? (
          <AccionesForm
            initial={acciones.data}
            onSave={(config) => guardedSave(() => acciones.save.mutateAsync(config))}
          />
        ) : (
          <p className="text-sm text-text-muted">
            {acciones.isError ? (acciones.error as Error).message : 'Cargando acciones...'}
          </p>
        )}
      </div>

      <div className="mt-6 rounded-md border border-border bg-surface p-4">
        <h2 className="mb-2 text-sm font-medium text-text">Periodicidad de reentrenamiento</h2>
        {reentrenamiento.data ? (
          <>
            <RetrainingPeriodForm
              initial={reentrenamiento.data.periodo_dias}
              onSave={(periodoDias) =>
                guardedSave(() => reentrenamiento.save.mutateAsync(periodoDias))
              }
            />
            <p className="mt-3 text-xs text-text-muted">{reentrenamiento.data.nota}</p>
          </>
        ) : (
          <p className="text-sm text-text-muted">
            {reentrenamiento.isError
              ? (reentrenamiento.error as Error).message
              : 'Cargando periodicidad...'}
          </p>
        )}
      </div>

      <div className="mt-6 rounded-md border border-border bg-surface p-4">
        <h2 className="mb-2 text-sm font-medium text-text">Notificaciones</h2>
        {notificaciones.data ? (
          <NotificacionesForm
            initial={notificaciones.data}
            onSave={(config) => guardedSave(() => notificaciones.save.mutateAsync(config))}
          />
        ) : (
          <p className="text-sm text-text-muted">
            {notificaciones.isError
              ? (notificaciones.error as Error).message
              : 'Cargando notificaciones...'}
          </p>
        )}
      </div>
    </div>
  )
}

export default ThresholdsConfigPage
