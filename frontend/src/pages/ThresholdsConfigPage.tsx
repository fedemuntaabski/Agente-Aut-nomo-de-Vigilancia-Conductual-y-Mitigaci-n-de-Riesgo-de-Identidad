import { useUmbrales } from '../hooks/useUmbrales'
import { useAcciones } from '../hooks/useAcciones'
import { useReentrenamiento } from '../hooks/useReentrenamiento'
import ThresholdsForm from '../components/ThresholdsForm'
import AccionesForm from '../components/AccionesForm'
import RetrainingPeriodForm from '../components/RetrainingPeriodForm'
import LoadingState from '../components/LoadingState'
import ErrorState from '../components/ErrorState'

function ThresholdsConfigPage() {
  const { data, isPending, isError, error, refetch, save } = useUmbrales()
  const acciones = useAcciones()
  const reentrenamiento = useReentrenamiento()

  if (isPending) return <LoadingState label="Cargando umbrales..." />
  if (isError) return <ErrorState message={(error as Error).message} onRetry={refetch} />

  return (
    <div>
      <h1 className="mb-4 text-lg font-semibold text-text">Configuración de umbrales</h1>
      <ThresholdsForm
        initial={data}
        onSave={async (config) => {
          await save.mutateAsync(config)
        }}
      />

      <div className="mt-6 rounded-md border border-border bg-surface p-4">
        <h2 className="mb-2 text-sm font-medium text-text">Acción por nivel</h2>
        {acciones.data ? (
          <AccionesForm
            initial={acciones.data}
            onSave={async (config) => {
              await acciones.save.mutateAsync(config)
            }}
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
              onSave={async (periodoDias) => {
                await reentrenamiento.save.mutateAsync(periodoDias)
              }}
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
    </div>
  )
}

export default ThresholdsConfigPage
