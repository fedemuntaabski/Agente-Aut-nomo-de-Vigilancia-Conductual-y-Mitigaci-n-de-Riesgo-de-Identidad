import { useState } from 'react'
import { useUmbrales } from '../hooks/useUmbrales'
import { useAcciones } from '../hooks/useAcciones'
import { useReentrenamiento } from '../hooks/useReentrenamiento'
import ThresholdsForm from '../components/ThresholdsForm'
import AccionesForm from '../components/AccionesForm'
import RetrainingPeriodForm from '../components/RetrainingPeriodForm'
import LoadingState from '../components/LoadingState'
import ErrorState from '../components/ErrorState'
import AdminKeyForm from '../components/AdminKeyForm'
import { ApiError } from '../api/client'
import { clearDashboardKey, hasDashboardKey } from '../lib/dashboardAuth'

function ThresholdsConfigPage() {
  const [unlocked, setUnlocked] = useState(hasDashboardKey)
  const [keyInvalid, setKeyInvalid] = useState(false)
  const { data, isPending, isError, error, refetch, save } = useUmbrales()
  const acciones = useAcciones()
  const reentrenamiento = useReentrenamiento()

  // Detecta 401/403 de cualquiera de las 3 mutaciones de escritura: la key guardada
  // dejó de servir (borrada, rotada, nunca fue válida). Limpia y vuelve al formulario
  // en vez de dejar que el error genérico llegue al formulario hijo.
  async function guardedSave<T>(mutate: () => Promise<T>): Promise<void> {
    try {
      await mutate()
    } catch (err) {
      if (err instanceof ApiError && (err.status === 401 || err.status === 403)) {
        clearDashboardKey()
        setUnlocked(false)
        setKeyInvalid(true)
        return
      }
      throw err
    }
  }

  if (!unlocked) {
    return (
      <AdminKeyForm
        invalid={keyInvalid}
        onSubmit={() => {
          setKeyInvalid(false)
          setUnlocked(true)
        }}
      />
    )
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
    </div>
  )
}

export default ThresholdsConfigPage
