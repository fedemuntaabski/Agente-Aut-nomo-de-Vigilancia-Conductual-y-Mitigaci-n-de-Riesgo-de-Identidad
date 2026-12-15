import { Bell, ClipboardList, Fingerprint, GraduationCap, RotateCcw, SlidersHorizontal, Workflow } from 'lucide-react'
import type { ComponentType } from 'react'
import { useUmbrales } from '../hooks/useUmbrales'
import { useAcciones } from '../hooks/useAcciones'
import { useReentrenamiento } from '../hooks/useReentrenamiento'
import { useReentrenamientoLog } from '../hooks/useReentrenamientoLog'
import { useNotificaciones } from '../hooks/useNotificaciones'
import { useAprendizaje } from '../hooks/useAprendizaje'
import { useIam } from '../hooks/useIam'
import IamProvidersForm from '../components/IamProvidersForm'
import ThresholdsForm from '../components/ThresholdsForm'
import AccionesForm from '../components/AccionesForm'
import RetrainingPeriodForm from '../components/RetrainingPeriodForm'
import RetrainingLogForm from '../components/RetrainingLogForm'
import NotificacionesForm from '../components/NotificacionesForm'
import AprendizajeThresholdForm from '../components/AprendizajeThresholdForm'
import LoadingState from '../components/LoadingState'
import ErrorState from '../components/ErrorState'
import Card from '../components/Card'
import PageHeader from '../components/PageHeader'
import { ApiError } from '../api/client'
import { getDashboardRole } from '../lib/dashboardAuth'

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
  const aprendizaje = useAprendizaje()
  const iam = useIam()

  const role = getDashboardRole()
  const isOperador = role === 'operador'

  // Login conectado (App.tsx: ruta /login + gate ProtectedShell) gatea la ruta, y el modo
  // solo-lectura de acá abajo (readOnly={isOperador}) gatea la UI — pero ninguno de los dos
  // cambia la autorización real de los PUT /config/*, que sigue siendo exclusivamente
  // X-API-Key. El único fallo real posible en un PUT admin-only sigue siendo 403 por token
  // de sesión vencido o inválido (rol admin) o por rol sin permiso de escritura
  // (rol operador); se traduce a un mensaje accionable que el form hijo ya sabe mostrar en
  // su propio bloque de error.
  async function guardedSave<T>(mutate: () => Promise<T>): Promise<void> {
    try {
      await mutate()
    } catch (err) {
      if (err instanceof ApiError && err.status === 403) {
        throw new Error(
          isOperador
            ? 'Tu rol no tiene permiso para modificar esta configuración.'
            : 'No se pudo guardar: la clave de administrador del dashboard falta o no es válida. Avisá a quien administra el sistema.',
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
        description="Rangos de riesgo, acciones automáticas, periodicidad de reentrenamiento y notificaciones del sistema."
      />

      {isOperador && (
        <div className="mb-4 rounded-md border border-border-strong bg-surface-hover px-4 py-3 text-sm text-text-secondary">
          Modo solo lectura — iniciá sesión como admin para modificar la configuración.
        </div>
      )}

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
              readOnly={isOperador}
            />
          </Card>
        </section>

        <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
          <section className="flex flex-col">
            <SectionHeader
              icon={Workflow}
              title="Acción por nivel"
              description="Acción automática disparada al alcanzar cada nivel de riesgo."
            />
            <Card className="flex flex-1 flex-col">
              {acciones.data ? (
                <AccionesForm
                  initial={acciones.data}
                  onSave={(config) => guardedSave(() => acciones.save.mutateAsync(config))}
                  readOnly={isOperador}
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
                    readOnly={isOperador}
                  />
                  <p className="mx-auto mt-3 max-w-xs text-center text-xs text-text-muted">
                    Con el reentrenamiento automático desactivado, el reentrenamiento sigue siendo
                    manual; si se activa, el sistema lo dispara solo.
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

          <section className="flex flex-col">
            <SectionHeader
              icon={GraduationCap}
              title="Umbral de aprendizaje"
              description="Cantidad de eventos por debajo de la cual un usuario se considera en aprendizaje."
            />
            <Card className="flex flex-1 flex-col justify-center">
              {aprendizaje.data ? (
                <AprendizajeThresholdForm
                  initial={aprendizaje.data.umbral_usuario_nuevo_total_events}
                  onSave={(umbral) => guardedSave(() => aprendizaje.save.mutateAsync(umbral))}
                  readOnly={isOperador}
                />
              ) : (
                <p className="text-sm text-text-muted">
                  {aprendizaje.isError ? (aprendizaje.error as Error).message : 'Cargando umbral...'}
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
                readOnly={isOperador}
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
            icon={Fingerprint}
            title="Proveedores de identidad (IAM)"
            description="Sistemas de identidad a los que se une el UEBA: lee rol y departamento, y devuelve el nivel de riesgo."
          />
          <Card>
            {iam.data ? (
              <IamProvidersForm
                key={JSON.stringify(iam.data.proveedores)}
                initial={iam.data}
                onSave={(proveedores) => guardedSave(() => iam.save.mutateAsync(proveedores))}
                onProbar={async () => (await iam.probar.mutateAsync()).resultados}
                readOnly={isOperador}
              />
            ) : (
              <p className="text-sm text-text-muted">
                {iam.isError ? (iam.error as Error).message : 'Cargando proveedores...'}
              </p>
            )}
          </Card>
        </section>

        <section>
          <SectionHeader
            icon={ClipboardList}
            title="Log de reentrenamientos"
            description="Registro manual de los reentrenamientos realizados: fecha, eventos usados y variación de la métrica."
          />
          <Card>
            <RetrainingLogForm
              data={reentrenamientoLog.data}
              isPending={reentrenamientoLog.isPending}
              isError={reentrenamientoLog.isError}
              onCreate={(entry) => guardedSave(() => reentrenamientoLog.create.mutateAsync(entry))}
              readOnly={isOperador}
            />
          </Card>
        </section>
      </div>
    </div>
  )
}

export default ThresholdsConfigPage
