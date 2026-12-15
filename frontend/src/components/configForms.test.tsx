import { describe, expect, it, vi } from 'vitest'
import { fireEvent, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import type { ReactNode } from 'react'
import IamProvidersForm from './IamProvidersForm'
import RetrainingLogForm from './RetrainingLogForm'
import NotificacionesForm from './NotificacionesForm'
import RetrainingPeriodForm from './RetrainingPeriodForm'
import AccionesForm from './AccionesForm'
import AprendizajeThresholdForm from './AprendizajeThresholdForm'
import type { IAMConfig } from '../types'

// Sin umbrales cargados (query deshabilitada) los forms usan los 4 niveles por defecto.
function conQuery(ui: ReactNode) {
  const qc = new QueryClient({ defaultOptions: { queries: { enabled: false } } })
  return render(<QueryClientProvider client={qc}>{ui}</QueryClientProvider>)
}

const guardarOk = () => vi.fn().mockResolvedValue(undefined)
const guardarFalla = (msg: string) => vi.fn().mockRejectedValue(new Error(msg))

const KEYCLOAK = {
  nombre: 'socio',
  tipo: 'keycloak' as const,
  base_url: 'http://keycloak:8080',
  realm: 'ueba',
  client_id: 'ueba-api',
  secret_env: 'KEYCLOAK_SOCIO_CLIENT_SECRET',
  tenant: '',
  secret_definido: true,
}
const ENTRA = {
  nombre: 'acme',
  tipo: 'entra' as const,
  base_url: '',
  realm: '',
  client_id: 'app-id',
  secret_env: 'ENTRA_ACME_CLIENT_SECRET',
  tenant: 'acme.onmicrosoft.com',
  secret_definido: false,
}
const IAM_REDIS: IAMConfig = { proveedores: [KEYCLOAK, ENTRA], origen: 'redis', iam_provider_env: 'keycloak' }

describe('IamProvidersForm', () => {
  it('muestra cada proveedor con el estado de su secreto y los campos segun el tipo', () => {
    conQuery(<IamProvidersForm initial={IAM_REDIS} onSave={guardarOk()} onProbar={vi.fn()} />)
    expect(screen.getByText(/Configuración guardada desde el dashboard/)).toBeInTheDocument()
    expect(screen.getByText('Variable definida en el servidor.')).toBeInTheDocument()
    expect(screen.getByText('Variable NO definida en el servidor.')).toBeInTheDocument()
    expect(screen.getByLabelText('Tenant')).toHaveValue('acme.onmicrosoft.com')
    expect(screen.getByLabelText('Realm')).toHaveValue('ueba')
    expect(screen.getAllByRole('button', { name: 'Subir' })[0]).toBeDisabled()
    expect(screen.getAllByRole('button', { name: 'Bajar' })[1]).toBeDisabled()
  })

  it('reordena, edita, agrega y quita proveedores y guarda la lista resultante', async () => {
    const onSave = guardarOk()
    conQuery(<IamProvidersForm initial={IAM_REDIS} onSave={onSave} onProbar={vi.fn()} />)

    await userEvent.click(screen.getAllByRole('button', { name: 'Bajar' })[0])
    expect(screen.getAllByLabelText('Nombre').map((i) => (i as HTMLInputElement).value)).toEqual(['acme', 'socio'])
    await userEvent.click(screen.getAllByRole('button', { name: 'Subir' })[1])
    expect(screen.getAllByLabelText('Nombre').map((i) => (i as HTMLInputElement).value)).toEqual(['socio', 'acme'])

    await userEvent.click(screen.getByRole('button', { name: /Agregar proveedor/ }))
    const nuevo = screen.getAllByRole('listitem')[2]
    await userEvent.type(within(nuevo).getByLabelText('Nombre'), 'filial')
    await userEvent.type(within(nuevo).getByLabelText('URL base'), 'https://sso.filial')
    await userEvent.type(within(nuevo).getByLabelText('Realm'), 'filial')
    await userEvent.type(within(nuevo).getByLabelText('Client ID'), 'ueba')
    await userEvent.type(within(nuevo).getByLabelText('Variable del secreto'), 'FILIAL')
    await userEvent.selectOptions(within(nuevo).getByLabelText('Tipo'), 'entra')
    await userEvent.type(within(nuevo).getByLabelText('Tenant'), 'filial.onmicrosoft.com')

    await userEvent.click(within(screen.getAllByRole('listitem')[1]).getByRole('button', { name: 'Quitar' }))
    await userEvent.click(screen.getByRole('button', { name: 'Guardar proveedores' }))

    expect(await screen.findByText(/Proveedores guardados/)).toBeInTheDocument()
    expect(onSave).toHaveBeenCalledWith([
      KEYCLOAK,
      {
        nombre: 'filial',
        tipo: 'entra',
        base_url: 'https://sso.filial',
        realm: 'filial',
        client_id: 'ueba',
        secret_env: 'KEYCLOAK_FILIAL',
        tenant: 'filial.onmicrosoft.com',
      },
    ])
  })

  it('no deja agregar mas de 5 proveedores', async () => {
    const cinco = Array.from({ length: 5 }, (_, i) => ({ ...KEYCLOAK, nombre: `p${i}` }))
    conQuery(<IamProvidersForm initial={{ ...IAM_REDIS, proveedores: cinco }} onSave={guardarOk()} onProbar={vi.fn()} />)
    expect(screen.getByRole('button', { name: /Agregar proveedor/ })).toBeDisabled()
  })

  it('muestra el error de guardado', async () => {
    conQuery(<IamProvidersForm initial={IAM_REDIS} onSave={guardarFalla('IAM invalido')} onProbar={vi.fn()} />)
    await userEvent.click(screen.getByRole('button', { name: 'Guardar proveedores' }))
    expect(await screen.findByText('IAM invalido')).toBeInTheDocument()
  })

  it('probar conexion lista OK y ERROR por proveedor, y muestra un fallo de la prueba', async () => {
    const onProbar = vi
      .fn()
      .mockResolvedValueOnce([
        { proveedor: 'socio', ok: true, ms: 12, error: null },
        { proveedor: 'acme', ok: false, ms: 3000, error: 'timeout' },
      ])
      .mockRejectedValueOnce(new Error('sin red'))
    conQuery(<IamProvidersForm initial={IAM_REDIS} onSave={guardarOk()} onProbar={onProbar} />)

    await userEvent.click(screen.getByRole('button', { name: 'Probar conexión' }))
    expect(await screen.findByText(/OK · /)).toHaveTextContent('OK · socio · 12 ms')
    expect(screen.getByText(/ERROR · /)).toHaveTextContent('ERROR · acme · 3000 ms · timeout')

    await userEvent.click(screen.getByRole('button', { name: 'Probar conexión' }))
    expect(await screen.findByText('sin red')).toBeInTheDocument()
    expect(screen.queryByText(/OK · /)).toBeNull()
  })

  it('con proveedores por entorno prueba al abrir; sin proveedores avisa que rige la variable', async () => {
    const onProbar = vi.fn().mockRejectedValue(new Error('x'))
    const { unmount } = conQuery(
      <IamProvidersForm initial={{ ...IAM_REDIS, origen: 'entorno' }} onSave={guardarOk()} onProbar={onProbar} />,
    )
    expect(screen.getByText(/Proveedor desplegado en el servidor \(IAM_PROVIDER=keycloak\)/)).toBeInTheDocument()
    expect(onProbar).toHaveBeenCalledTimes(1)
    unmount()

    conQuery(
      <IamProvidersForm
        initial={{ proveedores: [], origen: 'entorno', iam_provider_env: 'none' }}
        onSave={guardarOk()}
        onProbar={onProbar}
      />,
    )
    expect(screen.getByText(/rige la variable de entorno IAM_PROVIDER \(none\)/)).toBeInTheDocument()
    expect(screen.getByText('Ninguno configurado.')).toBeInTheDocument()
    expect(onProbar).toHaveBeenCalledTimes(1)
  })
})

describe('RetrainingLogForm', () => {
  function montar(props: Partial<Parameters<typeof RetrainingLogForm>[0]> = {}) {
    const onCreate = guardarOk()
    const utils = render(
      <RetrainingLogForm data={{ items: [], postgres_ok: true }} isPending={false} isError={false} onCreate={onCreate} {...props} />,
    )
    const fecha = utils.container.querySelector('input[type="date"]') as HTMLInputElement
    return { onCreate, fecha }
  }

  it('valida fecha, variacion y actor antes de registrar', async () => {
    const { onCreate, fecha } = montar()
    const registrar = screen.getByRole('button', { name: 'Registrar reentrenamiento' })

    await userEvent.click(registrar)
    expect(screen.getByText('La fecha es obligatoria.')).toBeInTheDocument()

    fireEvent.change(fecha, { target: { value: '2026-12-01' } })
    await userEvent.click(registrar)
    expect(screen.getByText('La variación de métrica es obligatoria.')).toBeInTheDocument()

    await userEvent.type(screen.getByPlaceholderText(/AUC/), 'recall 0.70 -> 0.78')
    await userEvent.type(screen.getByPlaceholderText('ej. admin_juan'), '   ')
    await userEvent.click(registrar)
    expect(screen.getByText('El actor no puede ser solo espacios.')).toBeInTheDocument()
    expect(onCreate).not.toHaveBeenCalled()
  })

  it('registra la entrada, avisa y limpia el formulario', async () => {
    const { onCreate, fecha } = montar()
    fireEvent.change(fecha, { target: { value: '2026-12-01' } })
    fireEvent.change(screen.getByRole('spinbutton'), { target: { value: '1500' } })
    await userEvent.type(screen.getByPlaceholderText(/AUC/), '  recall 0.70 -> 0.78 ')
    await userEvent.type(screen.getByPlaceholderText('ej. admin_juan'), 'admin_juan')
    await userEvent.click(screen.getByRole('button', { name: 'Registrar reentrenamiento' }))

    expect(await screen.findByText('Reentrenamiento registrado.')).toBeInTheDocument()
    expect(onCreate).toHaveBeenCalledWith({
      fecha: '2026-12-01',
      cantidad_eventos: 1500,
      variacion_metrica: 'recall 0.70 -> 0.78',
      actor: 'admin_juan',
    })
    expect(fecha).toHaveValue('')
    expect(screen.getByRole('spinbutton')).toHaveValue(0)
  })

  it('muestra el error de la API', async () => {
    const onCreate = guardarFalla('Postgres no disponible')
    const { fecha } = montar({ onCreate })
    fireEvent.change(fecha, { target: { value: '2026-12-01' } })
    await userEvent.type(screen.getByPlaceholderText(/AUC/), 'x')
    await userEvent.click(screen.getByRole('button', { name: 'Registrar reentrenamiento' }))
    expect(await screen.findByText('Postgres no disponible')).toBeInTheDocument()
  })

  it('refleja carga, error, Postgres caido y la lista de entradas', () => {
    const { unmount } = render(<RetrainingLogForm data={undefined} isPending isError={false} onCreate={guardarOk()} />)
    expect(screen.getByText('Cargando log...')).toBeInTheDocument()
    unmount()

    const r2 = render(<RetrainingLogForm data={{ items: [], postgres_ok: false }} isPending={false} isError={false} onCreate={guardarOk()} />)
    expect(screen.getByText(/no se pudo consultar el log/)).toBeInTheDocument()
    r2.unmount()

    render(
      <RetrainingLogForm
        data={{
          items: [
            { fecha: '2026-12-01', cantidad_eventos: 1500, variacion_metrica: 'recall 0.70 -> 0.78', actor: 'admin_juan', timestamp: '2026-12-01T10:00:00+00:00' },
            { fecha: '2026-11-01', cantidad_eventos: 900, variacion_metrica: 'sin cambios', actor: null, timestamp: '2026-11-01T10:00:00+00:00' },
          ],
          postgres_ok: true,
        }}
        isPending={false}
        isError={false}
        onCreate={guardarOk()}
        readOnly
      />,
    )
    expect(screen.getByText('1/12/2026')).toBeInTheDocument()
    expect(screen.getByText(/1500 eventos .* actor admin_juan/)).toBeInTheDocument()
    expect(screen.getByText(/^900 eventos/)).not.toHaveTextContent('actor')
    expect(screen.getByRole('button', { name: 'Registrar reentrenamiento' })).toBeDisabled()
  })
})

describe('NotificacionesForm', () => {
  const INICIAL = { emails_admin: ['soc@empresa.com'], notif_niveles: { bajo: false, medio: false, alto: true, critico: true } }

  it('alterna niveles, agrega y quita emails y guarda', async () => {
    const onSave = guardarOk()
    conQuery(<NotificacionesForm initial={INICIAL} onSave={onSave} />)
    const medio = screen.getByRole('checkbox', { name: 'Medio' })
    expect(medio).toHaveAttribute('aria-checked', 'false')
    await userEvent.click(medio)
    expect(medio).toHaveAttribute('aria-checked', 'true')
    await userEvent.click(screen.getByRole('checkbox', { name: 'Crítico' }))

    await userEvent.type(screen.getByPlaceholderText('nuevo@email.com'), 'ciso@empresa.com')
    await userEvent.click(screen.getByRole('button', { name: 'Agregar' }))
    expect(screen.getByText('ciso@empresa.com')).toBeInTheDocument()
    expect(screen.getByPlaceholderText('nuevo@email.com')).toHaveValue('')

    await userEvent.click(within(screen.getByText('soc@empresa.com').closest('li')!).getByRole('button', { name: 'Quitar' }))
    await userEvent.click(screen.getByRole('button', { name: 'Guardar notificaciones' }))

    expect(await screen.findByText('Emails guardados.')).toBeInTheDocument()
    expect(onSave).toHaveBeenCalledWith({
      emails_admin: ['ciso@empresa.com'],
      notif_niveles: { bajo: false, medio: true, alto: true, critico: false },
    })
  })

  it('rechaza un email invalido o repetido', async () => {
    conQuery(<NotificacionesForm initial={INICIAL} onSave={guardarOk()} />)
    const input = screen.getByPlaceholderText('nuevo@email.com')
    await userEvent.type(input, 'no-es-email')
    await userEvent.click(screen.getByRole('button', { name: 'Agregar' }))
    expect(screen.getByText('El email no tiene un formato válido.')).toBeInTheDocument()

    await userEvent.clear(input)
    await userEvent.type(input, 'soc@empresa.com')
    await userEvent.click(screen.getByRole('button', { name: 'Agregar' }))
    expect(screen.getByText('Ese email ya está en la lista.')).toBeInTheDocument()
  })

  it('sin emails lo indica y muestra el error de guardado', async () => {
    conQuery(<NotificacionesForm initial={{ ...INICIAL, emails_admin: [] }} onSave={guardarFalla('SMTP no configurado')} />)
    expect(screen.getByText('Ninguno configurado.')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Guardar notificaciones' }))
    expect(await screen.findByText('SMTP no configurado')).toBeInTheDocument()
  })
})

describe('RetrainingPeriodForm', () => {
  it('valida el rango de dias y el formato de la ventana horaria', async () => {
    const onSave = guardarOk()
    render(<RetrainingPeriodForm initial={30} initialVentana={null} onSave={onSave} />)
    const dias = screen.getByRole('spinbutton')

    // min/max del input frenan el submit nativo: se envia el form directo para probar la validacion propia.
    fireEvent.change(dias, { target: { value: '400' } })
    fireEvent.submit(dias.closest('form')!)
    expect(screen.getByText('La periodicidad debe estar entre 1 y 365 días.')).toBeInTheDocument()

    fireEvent.change(dias, { target: { value: '14' } })
    await userEvent.type(screen.getByPlaceholderText('HH:MM-HH:MM'), '25:00-02:00')
    await userEvent.click(screen.getByRole('button', { name: 'Guardar periodicidad' }))
    expect(screen.getByText(/La ventana horaria debe tener formato/)).toBeInTheDocument()
    expect(onSave).not.toHaveBeenCalled()
  })

  it('guarda periodo y ventana; una ventana vacia se manda como null', async () => {
    const onSave = guardarOk()
    render(<RetrainingPeriodForm initial={30} initialVentana="22:00-02:00" onSave={onSave} />)
    fireEvent.change(screen.getByRole('spinbutton'), { target: { value: '14' } })
    await userEvent.click(screen.getByRole('button', { name: 'Guardar periodicidad' }))
    expect(await screen.findByText('Periodicidad guardada.')).toBeInTheDocument()
    expect(onSave).toHaveBeenLastCalledWith(14, '22:00-02:00')

    await userEvent.clear(screen.getByPlaceholderText('HH:MM-HH:MM'))
    await userEvent.click(screen.getByRole('button', { name: 'Guardar periodicidad' }))
    expect(onSave).toHaveBeenLastCalledWith(14, null)
  })

  it('muestra el error de la API', async () => {
    render(<RetrainingPeriodForm initial={30} initialVentana={null} onSave={guardarFalla('fuera de ventana')} />)
    await userEvent.click(screen.getByRole('button', { name: 'Guardar periodicidad' }))
    expect(await screen.findByText('fuera de ventana')).toBeInTheDocument()
  })
})

describe('AccionesForm', () => {
  const INICIAL = { bajo: 'alertar', medio: 'alertar', alto: 'denegar_carpeta', critico: 'terminar_y_denegar' } as const

  it('cambia la accion de un nivel y la guarda', async () => {
    const onSave = guardarOk()
    conQuery(<AccionesForm initial={{ ...INICIAL }} onSave={onSave} />)
    const selects = screen.getAllByRole('combobox')
    expect(selects).toHaveLength(4)
    await userEvent.selectOptions(selects[1], 'suspender_proceso')
    await userEvent.click(screen.getByRole('button', { name: 'Guardar acciones' }))
    expect(await screen.findByText('Acciones guardadas.')).toBeInTheDocument()
    expect(onSave).toHaveBeenCalledWith({ ...INICIAL, medio: 'suspender_proceso' })
  })

  it('rechaza una config con menos de 3 niveles y muestra el error de la API', async () => {
    const onSave = guardarOk()
    const { unmount } = conQuery(<AccionesForm initial={{ bajo: 'alertar', alto: 'alertar' }} onSave={onSave} />)
    await userEvent.click(screen.getByRole('button', { name: 'Guardar acciones' }))
    expect(screen.getByText('Debe haber entre 3 y 6 niveles con acción asignada.')).toBeInTheDocument()
    expect(onSave).not.toHaveBeenCalled()
    unmount()

    conQuery(<AccionesForm initial={{ ...INICIAL }} onSave={guardarFalla('403 sin permiso')} />)
    await userEvent.click(screen.getByRole('button', { name: 'Guardar acciones' }))
    expect(await screen.findByText('403 sin permiso')).toBeInTheDocument()
  })
})

describe('AprendizajeThresholdForm', () => {
  it('valida el rango, guarda y muestra el error de la API', async () => {
    const onSave = vi.fn().mockResolvedValueOnce(undefined).mockRejectedValueOnce(new Error('valor rechazado'))
    render(<AprendizajeThresholdForm initial={20} onSave={onSave} />)
    const input = screen.getByRole('spinbutton')
    const guardar = screen.getByRole('button', { name: 'Guardar umbral' })

    fireEvent.change(input, { target: { value: '0' } })
    fireEvent.submit(input.closest('form')!)
    expect(screen.getByText('El umbral de aprendizaje debe estar entre 1 y 1000 eventos.')).toBeInTheDocument()

    fireEvent.change(input, { target: { value: '50' } })
    await userEvent.click(guardar)
    expect(await screen.findByText('Umbral guardado.')).toBeInTheDocument()
    expect(onSave).toHaveBeenCalledWith(50)

    await userEvent.click(guardar)
    expect(await screen.findByText('valor rechazado')).toBeInTheDocument()
  })
})
