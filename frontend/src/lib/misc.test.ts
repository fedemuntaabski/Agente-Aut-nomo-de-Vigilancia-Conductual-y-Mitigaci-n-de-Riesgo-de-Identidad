// Resto de src/lib: helpers chicos sin un archivo de test propio.
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { acknowledge, isAcknowledged } from './alertAck'
import { notificar, pedirPermiso, permisoActual, soportaNotificaciones } from './desktopNotify'
import { DIRECCION_TEXTO, featureLabel } from './featureLabels'
import { formatFecha, formatFechaHora } from './formatFecha'

beforeEach(() => sessionStorage.clear())

describe('alertAck', () => {
  it('acumula uids reconocidos en sessionStorage', () => {
    expect(isAcknowledged('a')).toBe(false)
    acknowledge('a')
    acknowledge('b')
    acknowledge('a')
    expect(isAcknowledged('a')).toBe(true)
    expect(JSON.parse(sessionStorage.getItem('ueba-alert-ack')!)).toEqual(['a', 'b'])
  })

  it('JSON corrupto se trata como vacio', () => {
    sessionStorage.setItem('ueba-alert-ack', '{no-json')
    expect(isAcknowledged('a')).toBe(false)
    acknowledge('a')
    expect(isAcknowledged('a')).toBe(true)
  })
})

describe('formatFecha', () => {
  it('fecha sin hora, sin correr el dia por zona horaria', () => {
    expect(formatFecha('2026-08-28')).toBe('28/8/2026')
    expect(formatFecha('2026-01-05T23:59:00Z')).toBe('5/1/2026')
    expect(formatFecha('basura')).toBe('basura')
  })

  it('fecha y hora: vacio, invalido y valido', () => {
    expect(formatFechaHora(null)).toBe('—')
    expect(formatFechaHora(undefined)).toBe('—')
    expect(formatFechaHora('no-fecha')).toBe('no-fecha')
    expect(formatFechaHora('2026-08-28T14:32:39')).toBe(new Date('2026-08-28T14:32:39').toLocaleString('es-AR'))
  })
})

describe('featureLabels', () => {
  it('traduce features conocidas y deja las desconocidas', () => {
    expect(featureLabel('off_hours_ratio')).toBe('Actividad fuera de horario')
    expect(featureLabel('feature_x')).toBe('feature_x')
    expect(DIRECCION_TEXTO.por_encima).toBe('por encima de lo habitual')
  })
})

describe('desktopNotify', () => {
  function stubNotification(permission: string, opts: { ctorThrows?: boolean; requestThrows?: boolean } = {}) {
    const ctor = vi.fn(function (this: unknown) {
      if (opts.ctorThrows) throw new Error('boom')
    })
    Object.assign(ctor, {
      permission,
      requestPermission: vi.fn(async () => {
        if (opts.requestThrows) throw new Error('boom')
        return 'granted'
      }),
    })
    vi.stubGlobal('Notification', ctor)
    return ctor
  }

  it('jsdom sin Notification: unsupported y no-op', async () => {
    expect(soportaNotificaciones()).toBe(false)
    expect(permisoActual()).toBe('unsupported')
    expect(await pedirPermiso()).toBe('unsupported')
    expect(() => notificar('t', 'c')).not.toThrow()
  })

  it('permiso concedido: crea la notificacion con tag y requireInteraction', () => {
    const ctor = stubNotification('granted')
    notificar('titulo', 'cuerpo', { tag: 'u1', fuerte: true })
    expect(ctor).toHaveBeenCalledWith('titulo', {
      body: 'cuerpo',
      tag: 'u1',
      requireInteraction: true,
      icon: '/favicon.svg',
    })
  })

  it('permiso denegado: no notifica', () => {
    const ctor = stubNotification('denied')
    expect(permisoActual()).toBe('denied')
    notificar('t', 'c')
    expect(ctor).not.toHaveBeenCalled()
  })

  it('constructor que tira: degrada en silencio', () => {
    stubNotification('granted', { ctorThrows: true })
    expect(() => notificar('t', 'c')).not.toThrow()
  })

  it('pedirPermiso devuelve el resultado, y si tira cae al permiso actual', async () => {
    stubNotification('default')
    expect(await pedirPermiso()).toBe('granted')
    stubNotification('denied', { requestThrows: true })
    expect(await pedirPermiso()).toBe('denied')
  })

  it('leer permission que tira: unsupported', () => {
    const ctor = stubNotification('granted')
    Object.defineProperty(ctor, 'permission', {
      get() {
        throw new Error('boom')
      },
    })
    expect(permisoActual()).toBe('unsupported')
  })
})
