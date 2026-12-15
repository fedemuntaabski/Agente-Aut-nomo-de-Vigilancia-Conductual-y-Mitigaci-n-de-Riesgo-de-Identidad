import { afterEach, describe, expect, it, vi } from 'vitest'
import { screen } from '@testing-library/react'
import AuditoriaPage from './AuditoriaPage'
import { mockApi, renderPagina, RespuestaHttp } from '../test/api'
import type { AuditoriaEntryOut } from '../types'

afterEach(() => {
  vi.unstubAllGlobals()
})

const TS = '2026-11-16T14:32:39+00:00'

const ITEMS: AuditoriaEntryOut[] = [
  {
    form: 'umbrales',
    actor: 'admin',
    before: { alto: [70, 90], critico: [90, 100.0001] },
    after: { alto: [75, 90], critico: [90, 100.0001] },
    timestamp: TS,
  },
  { form: 'acciones', actor: 'admin', before: { critico: 'alertar' }, after: { critico: 'terminar_y_denegar' }, timestamp: TS },
  {
    form: 'notificaciones',
    actor: 'admin',
    before: { emails_admin: ['soc@empresa.com'], notif_niveles: { alto: false, critico: true } },
    after: { emails_admin: ['soc@empresa.com', 'ciso@empresa.com'], notif_niveles: { alto: true, critico: true } },
    timestamp: TS,
  },
  {
    form: 'reentrenamiento',
    actor: 'admin',
    before: null,
    after: { periodo_dias: 7, ventana_horaria: '22:00-02:00', reentrenamiento_automatico: false },
    timestamp: TS,
  },
  {
    form: 'iam',
    actor: null,
    before: { proveedores: [] },
    after: { proveedores: [{ nombre: 'socio', tipo: 'keycloak', secret_env: 'KEYCLOAK_SOCIO_CLIENT_SECRET' }] },
    timestamp: TS,
  },
  { form: 'aprendizaje', actor: 'admin', before: { umbral_usuario_nuevo_total_events: 20 }, after: { umbral_usuario_nuevo_total_events: 20 }, timestamp: TS },
  { form: 'cuentas_servicio', actor: 'admin', before: { cuentas: { svc: 1 } }, after: { cuentas: 'svc-backup', extra: { a: 1 } }, timestamp: TS },
]

describe('AuditoriaPage', () => {
  it('muestra cada cambio de configuracion como antes → despues con rotulos legibles', async () => {
    mockApi({ 'GET /config/auditoria': { items: ITEMS, postgres_ok: true } })
    renderPagina(<AuditoriaPage />)

    expect(await screen.findByText('Umbrales')).toBeInTheDocument()
    expect(screen.getByTitle('alto')).toHaveTextContent('Alto: 70 a 90 → 75 a 90')
    expect(screen.getByTitle('critico')).toHaveTextContent('Crítico: Alertar → Terminar y denegar')
    expect(screen.getByTitle('emails_admin')).toHaveTextContent(
      'Emails admin: soc@empresa.com → soc@empresa.com, ciso@empresa.com',
    )
    expect(screen.getByTitle('notif_niveles.alto')).toHaveTextContent('Notifica por email: Alto: no → sí')
    expect(screen.queryByTitle('notif_niveles.critico')).toBeNull()
    // Primer registro (before null): solo el valor nuevo.
    expect(screen.getByTitle('periodo_dias')).toHaveTextContent('Período (días): 7')
    expect(screen.getByTitle('reentrenamiento_automatico')).toHaveTextContent('Reentrenamiento automático: no')
    expect(screen.getByTitle('proveedores')).toHaveTextContent('proveedores: (ninguno) → socio (keycloak)')
    expect(screen.getByText('Sin cambios detectables entre valores.')).toBeInTheDocument()
    expect(screen.getByTitle('cuentas')).toHaveTextContent('cuentas: {"svc":1} → svc-backup')
    expect(screen.getByTitle('extra.a')).toHaveTextContent('extra: A: — → 1')
    expect(screen.getByText('Proveedores de identidad (IAM)').parentElement).toHaveTextContent('actor')
  })

  it('sin cambios registrados lo indica', async () => {
    mockApi({ 'GET /config/auditoria': { items: [], postgres_ok: true } })
    renderPagina(<AuditoriaPage />)
    expect(await screen.findByText('Sin cambios registrados.')).toBeInTheDocument()
  })

  it('sin Postgres avisa que la auditoria no esta disponible', async () => {
    mockApi({ 'GET /config/auditoria': { items: [], postgres_ok: false } })
    renderPagina(<AuditoriaPage />)
    expect(await screen.findByText(/no se pudo consultar la auditoría/)).toBeInTheDocument()
  })

  it('muestra el error de la API', async () => {
    mockApi({ 'GET /config/auditoria': new RespuestaHttp(403, { detail: 'Sin permiso' }) })
    renderPagina(<AuditoriaPage />)
    expect(await screen.findByText('Sin permiso')).toBeInTheDocument()
  })
})
