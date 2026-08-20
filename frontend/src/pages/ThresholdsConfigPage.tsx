import { Bell, ClipboardList, RotateCcw, SlidersHorizontal, Workflow } from 'lucide-react'
import type { ComponentType } from 'react'
import { useUmbrales } from '../hooks/useUmbrales'
import { useAcciones } from '../hooks/useAcciones'
import { useReentrenamiento } from '../hooks/useReentrenamiento'
import { useReentrenamientoLog } from '../hooks/useReentrenamientoLog'
import { useNotificaciones } from '../hooks/useNotificaciones'
import ThresholdsForm from '../components/ThresholdsForm'
import AccionesForm from '../components/AccionesForm'
import RetrainingPeriodForm from '../components/RetrainingPeriodForm'
import RetrainingLogForm from '../components/RetrainingLogForm'
import NotificacionesForm from '../components/NotificacionesForm'
import LoadingState from '../components/LoadingState'
import ErrorState from '../components/ErrorState'
import Card from '../components/Card'
import PageHeader from '../components/PageHeader'
import { ApiError } from '../api/client'

function SectionHeader({
  icon: Icon,
  title,
  description,
}: {
  icon: ComponentType<{ className?: string }>
  title: string
  description: string
}) {
  return (
    <div className="mb-3">
      <div className="flex items-center gap-2">
        <Icon className="h-4 w-4 text-text-secondary" />
        <h2 className="section-title text-text">{title}</h2>
      </div>
      <p className="mt-1 text-xs text-text-muted">{description}</p>
    </div>
  )
}

function ThresholdsConfigPage() {
  const { data, isPending, isError, error, refetch, save } = useUmbrales()
  const acciones = useAcciones()
  const reentrenamiento = useReentrenamiento()
  const reentrenamientoLog = useReentrenamientoLog()
  const notificaciones = useNotificaciones()

  // Login conectado (App.tsx: ruta /login + gate ProtectedShell), pero es solo gate de
  // UX/routing vía sessionStorage (dashboardAuth.ts) — no cambia la autorización real de
  // los PUT /config/*, que sigue siendo exclusivamente X-API-Key. El único fallo real
  // posible en un PUT admin-only sigue siendo 403 por falta o desajuste de
  // VITE_SCORING_ADMIN_KEY; se traduce a un mensaje accionable que el form hijo ya sabe
  // mostrar en su propio bloque de error.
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
      <PageHeader
        icon={SlidersHorizontal}
        title="Configuración de umbrales"
        description="Rangos de riesgo, acciones automáticas, periodicidad de reentrenamiento y notificaciones del sistema UEBA."
      />

      <div className="space-y-6">
        <section>
          <SectionHeader
            icon={SlidersHorizontal}
            title="Umbrales por nivel"
            description="Rangos de score que determinan cada nivel de riesgo. Deben ser contiguos entre sí."
          />
          <Card>
            <ThresholdsForm
              initial={data}
              onSave={(config) => guardedSave(() => save.mutateAsync(config))}
            />
          </Card>
        </section>

        <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
          <section className="flex flex-col">
            <SectionHeader
              icon={Workflow}
              title="Acción por nivel"
              description="Acción automática disparada al alcanzar cada nivel de riesgo."
            />
            <Card className="flex flex-1 flex-col justify-center">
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
            </Card>
          </section>

          <section className="flex flex-col">
            <SectionHeader
              icon={RotateCcw}
              title="Periodicidad de reentrenamiento"
              description="Cada cuántos días se reentrena el modelo de scoring."
            />
            <Card className="flex flex-1 flex-col justify-center">
              {reentrenamiento.data ? (
                <>
                  <RetrainingPeriodForm
                    initial={reentrenamiento.data.periodo_dias}
                    initialVentana={reentrenamiento.data.ventana_horaria}
                    onSave={(periodoDias, ventanaHoraria) =>
                      guardedSave(() => reentrenamiento.save.mutateAsync({ periodoDias, ventanaHoraria }))
                    }
                  />
                  <p className="mx-auto mt-3 max-w-xs text-center text-xs text-text-muted">
                    {reentrenamiento.data.nota}
                  </p>
                </>
              ) : (
                <p className="text-sm text-text-muted">
                  {reentrenamiento.isError
                    ? (reentrenamiento.error as Error).message
                    : 'Cargando periodicidad...'}
                </p>
              )}
            </Card>
          </section>
        </div>

        <section>
          <SectionHeader
            icon={Bell}
            title="Notificaciones"
            description="Emails que reciben alertas y niveles de riesgo que disparan una notificación."
          />
          <Card>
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
          </Card>
        </section>

        <section>
          <SectionHeader
            icon={ClipboardList}
            title="Log de reentrenamientos"
            description="Registro manual de reentrenamientos corridos (Fase4-6): fecha, eventos usados, variación de métrica."
          />
          <Card>
            <RetrainingLogForm
              data={reentrenamientoLog.data}
              isPending={reentrenamientoLog.isPending}
              isError={reentrenamientoLog.isError}
              onCreate={(entry) => guardedSave(() => reentrenamientoLog.create.mutateAsync(entry))}
            />
          </Card>
        </section>
      </div>
    </div>
  )
}

export default ThresholdsConfigPage
