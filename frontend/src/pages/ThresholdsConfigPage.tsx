import { useUmbrales } from '../hooks/useUmbrales'
import ThresholdsForm from '../components/ThresholdsForm'
import LoadingState from '../components/LoadingState'
import ErrorState from '../components/ErrorState'

function ThresholdsConfigPage() {
  const { data, isPending, isError, error, refetch, save } = useUmbrales()

  if (isPending) return <LoadingState label="Cargando umbrales..." />
  if (isError) return <ErrorState message={(error as Error).message} onRetry={refetch} />

  return (
    <div>
      <h1 className="mb-4 text-lg font-semibold text-slate-900">Configuración de umbrales</h1>
      <ThresholdsForm
        initial={data}
        onSave={async (config) => {
          await save.mutateAsync(config)
        }}
      />
    </div>
  )
}

export default ThresholdsConfigPage
