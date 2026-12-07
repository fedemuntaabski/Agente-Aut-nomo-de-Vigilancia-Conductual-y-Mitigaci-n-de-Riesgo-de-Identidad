import { afterEach, describe, expect, it, vi } from 'vitest'
import { cuerpoEvento, diffUsuarios, esAccionFuerte, snapshotDe, textoScore, tituloEvento } from './riskDiff'
import type { DemoEvent } from './riskDiff'
import { notificar, pedirPermiso, permisoActual, soportaNotificaciones } from './desktopNotify'
import { accionLabel, accionTexto, featureFrase, featureLabel, intensidadDesvio, intensidadPct, tipoEventoLabel } from './featureLabels'
import {
  franjaDeScore,
  nivelAccentClassName,
  nivelCssVar,
  nivelLabel,
  nivelPeso,
  nivelRowAccentClassName,
  nivelStyle,
  nivelTextClassName,
} from './nivelDisplay'
import { acknowledge, isAcknowledged } from './alertAck'
import { formatFecha, formatFechaHora, hora } from './formatFecha'
import { USUARIOS, usuario } from '../test/fixtures/datos'

const ORDEN = ['bajo', 'medio', 'alto', 'critico']

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('riskDiff', () => {
  const previo = snapshotDe([
    usuario({ uid: 'sube', nivel_sugerido: 'medio', risk_score_hibrido: 45 }),
    usuario({ uid: 'delta', nivel_sugerido: 'alto', risk_score_hibrido: 72 }),
    usuario({ uid: 'quieto', nivel_sugerido: 'alto', risk_score_hibrido: 72 }),
    usuario({ uid: 'bajo-ruido', nivel_sugerido: 'bajo', risk_score_hibrido: 5 }),
  ])

  it('la primera foto solo siembra la baseline', () => {
    expect(diffUsuarios(new Map(), USUARIOS.items, ORDEN)).toEqual([])
  })

  it('detecta cambios de nivel, saltos de score y usuarios nuevos, ordenados por severidad', () => {
    const eventos = diffUsuarios(
      previo,
      [
        usuario({ uid: 'sube', nivel_sugerido: 'critico', risk_score_hibrido: 96, accion_sugerida: 'terminar_y_denegar' }),
        usuario({ uid: 'delta', nivel_sugerido: 'alto', risk_score_hibrido: 80 }),
        usuario({ uid: 'quieto', nivel_sugerido: 'alto', risk_score_hibrido: 74 }),
        usuario({ uid: 'bajo-ruido', nivel_sugerido: 'bajo', risk_score_hibrido: 30 }),
        usuario({ uid: 'nuevo-medio', nivel_sugerido: 'medio', risk_score_hibrido: 50 }),
        usuario({ uid: 'nuevo-bajo', nivel_sugerido: 'bajo' }),
      ],
      ORDEN,
    )
    expect(eventos.map((e) => [e.uid, e.motivo, e.enforcement])).toEqual([
      ['sube', 'nivel', true],
      ['delta', 'score', false],
      ['nuevo-medio', 'nuevo', false],
    ])
    expect(eventos[0].nivelPrevio).toBe('medio')
    expect(eventos[2].nivelPrevio).toBeNull()
  })

  it('arma el texto del aviso segun el motivo', () => {
    const base: DemoEvent = { uid: 'ana', nivel: 'alto', nivelPrevio: 'medio', score: 72.34, accion: 'denegar_carpeta', motivo: 'nivel', enforcement: false, ts: 0 }
    expect(tituloEvento(base)).toBe('ana → Alto')
    expect(cuerpoEvento(base)).toBe('Medio → Alto · score 72.3 · acción denegar_carpeta')
    expect(tituloEvento({ ...base, motivo: 'nuevo' })).toBe('ana · nuevo en Alto')
    expect(tituloEvento({ ...base, motivo: 'score' })).toBe('ana · Alto')
    expect(cuerpoEvento({ ...base, motivo: 'score', score: null, accion: null })).toBe('Nivel Alto · sin score')
    expect(tituloEvento({ ...base, enforcement: true, accion: 'terminar_procesos' })).toBe(
      '⚠ Acción de enforcement: terminar_procesos sobre ana',
    )
    expect(textoScore(null)).toBe('sin score')
    expect(esAccionFuerte(null)).toBe(false)
    expect(esAccionFuerte('terminar_procesos')).toBe(true)
  })
})

describe('desktopNotify', () => {
  function stubNotification(permission: string, opciones: { falla?: boolean; pedir?: () => Promise<string> } = {}) {
    const creadas: Array<[string, NotificationOptions]> = []
    class FakeNotification {
      static permission = permission
      static requestPermission = opciones.pedir ?? (async () => 'granted')
      constructor(titulo: string, opts: NotificationOptions) {
        if (opciones.falla) throw new Error('bloqueado')
        creadas.push([titulo, opts])
      }
    }
    vi.stubGlobal('Notification', FakeNotification)
    return creadas
  }

  it('sin soporte del navegador degrada a "unsupported" sin tirar', async () => {
    vi.stubGlobal('Notification', undefined)
    Reflect.deleteProperty(window, 'Notification')
    expect(soportaNotificaciones()).toBe(false)
    expect(permisoActual()).toBe('unsupported')
    expect(await pedirPermiso()).toBe('unsupported')
    expect(() => notificar('t', 'c')).not.toThrow()
  })

  it('con permiso concedido crea la notificacion con tag y requireInteraction', () => {
    const creadas = stubNotification('granted')
    notificar('Titulo', 'Cuerpo', { tag: 'ana', fuerte: true })
    expect(creadas).toEqual([['Titulo', { body: 'Cuerpo', tag: 'ana', requireInteraction: true, icon: '/favicon.svg' }]])
  })

  it('sin permiso no notifica y si el constructor falla no rompe', () => {
    const creadas = stubNotification('default')
    notificar('t', 'c')
    expect(creadas).toEqual([])
    stubNotification('granted', { falla: true })
    expect(() => notificar('t', 'c')).not.toThrow()
  })

  it('pedirPermiso devuelve la respuesta del navegador o el permiso actual si falla', async () => {
    stubNotification('default', { pedir: async () => 'denied' })
    expect(await pedirPermiso()).toBe('denied')
    stubNotification('default', { pedir: async () => Promise.reject(new Error('x')) })
    expect(await pedirPermiso()).toBe('default')
  })
})

describe('featureLabels', () => {
  it('traduce features, tipos de evento y acciones, y deja tal cual lo desconocido', () => {
    expect(featureLabel('avg_hour')).toBe('Hora promedio')
    expect(featureLabel('otra')).toBe('otra')
    expect(featureFrase({ feature: 'avg_hour', z_score: -2, direccion: 'por_debajo' })).toBe(
      'Trabajó más temprano en el día de lo habitual',
    )
    expect(featureFrase({ feature: 'otra', z_score: 2, direccion: 'por_encima' })).toBe('otra por encima de lo habitual')
    expect(tipoEventoLabel('login_successful')).toBe('inició sesión')
    expect(tipoEventoLabel('usb_inserted')).toBe('usb_inserted')
    expect(accionTexto('terminar_procesos')).toBe('cerrar los procesos marcados')
    expect(accionTexto('notificar_admin')).toBe('notificar_admin')
    expect(accionLabel('notificar_admin')).toBe('Notificar admin')
    expect(accionLabel('otra')).toBe('otra')
  })

  it('gradua la intensidad del desvio y satura la barra en |z| = 6', () => {
    expect([1.5, -2.5, 4, 7].map(intensidadDesvio)).toEqual(['Algo', 'Bastante', 'Muy', 'Extremadamente'])
    expect(intensidadPct(-3)).toBe(0.5)
    expect(intensidadPct(12)).toBe(1)
  })
})

describe('nivelDisplay', () => {
  const SEIS = ['bajo', 'medio', 'alto', 'critico', 'severo', 'extremo']

  it('rotula niveles por defecto, personalizados y sin datos', () => {
    expect(nivelLabel('critico')).toBe('Crítico')
    expect(nivelLabel('extremo')).toBe('Extremo')
    expect(nivelLabel(null)).toBe('Sin datos')
  })

  it('asigna estilos por posicion, con fallback para niveles desconocidos', () => {
    expect(nivelStyle('extremo', SEIS).className).toContain('bg-risk-sixth-bg')
    expect(nivelStyle('otro', SEIS).Icon).toBeNull()
    expect(nivelAccentClassName('severo', SEIS)).toBe('border-l-2 border-l-risk-fifth-text')
    expect(nivelAccentClassName(null, SEIS)).toBe('border-l-2 border-l-transparent')
    expect(nivelTextClassName('medio', SEIS)).toBe('text-risk-medium-text')
    expect(nivelTextClassName('otro', SEIS)).toBe('text-text')
    expect(nivelRowAccentClassName('critico', SEIS)).toBe('border-l-2 border-l-transparent')
    expect(nivelRowAccentClassName('extremo', SEIS)).toBe('border-l-2 border-l-risk-sixth-text')
    expect(nivelCssVar('alto', SEIS, 'bg')).toBe('var(--risk-high-bg)')
    expect(nivelCssVar(null, SEIS, 'dot')).toBe('var(--text-muted)')
    expect(nivelCssVar('otro', SEIS, 'border')).toBe('transparent')
    expect(nivelPeso(null, ORDEN)).toBe(4)
  })

  it('ubica un score en la franja de los umbrales vigentes', () => {
    const umbrales = { bajo: [0, 40], medio: [40, 70], alto: [70, 100.0001] } as const
    expect(franjaDeScore(40, umbrales)).toBe('medio')
    expect(franjaDeScore(null, umbrales)).toBeUndefined()
    expect(franjaDeScore(50, undefined)).toBeUndefined()
  })
})

describe('alertAck', () => {
  it('recuerda las alertas reconocidas y tolera un storage corrupto', () => {
    expect(isAcknowledged('ana')).toBe(false)
    acknowledge('ana')
    acknowledge('beto')
    expect(isAcknowledged('ana')).toBe(true)
    sessionStorage.setItem('ueba-alert-ack', '{no es json')
    expect(isAcknowledged('ana')).toBe(false)
  })
})

describe('formatFecha', () => {
  it('formatea fechas validas y devuelve el valor crudo si no lo son', () => {
    expect(formatFechaHora(null)).toBe('—')
    expect(formatFechaHora('no-fecha')).toBe('no-fecha')
    expect(formatFechaHora('2017-12-11T09:24:14')).toBe(new Date('2017-12-11T09:24:14').toLocaleString('es-AR'))
    expect(formatFecha('2017-12-01T00:00:00Z')).toBe('1/12/2017')
    expect(formatFecha('ayer')).toBe('ayer')
    expect(hora('no-fecha')).toBe('no-fecha')
    expect(hora('2017-12-11T09:24:14')).toBe('09:24:14')
  })
})
