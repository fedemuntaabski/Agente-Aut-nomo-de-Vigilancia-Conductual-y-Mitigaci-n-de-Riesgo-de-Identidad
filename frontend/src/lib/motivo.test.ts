import { describe, expect, it } from 'vitest'
import { reglasDelMotivo } from './motivo'
import { esNovedad, featureFrase, minusculaInicial } from './featureLabels'

describe('reglasDelMotivo', () => {
  it('sin motivo no devuelve reglas', () => {
    expect(reglasDelMotivo(null)).toEqual([])
    expect(reglasDelMotivo('Score ISO calibrado.')).toEqual([])
  })

  it('reconoce las cuatro reglas de nivel que escribe la API', () => {
    const motivo =
      'Score ISO calibrado. Nivel elevado por primer acceso a carpeta:Sueldos (novedad sobre el cuantil movil). ' +
      'Nivel bajado a medio: 120 eventos <= 2 x p90 propio. ' +
      'Nivel minimo alto por exposicion de contenido existente hacia un destino externo nuevo: 203.0.113.7. ' +
      'Nivel minimo critico por ubicacion nueva (RU), regla de ubicacion.'
    const reglas = reglasDelMotivo(motivo)
    expect(reglas).toHaveLength(4)
    expect(reglas[0]).toMatch(/^La regla de ubicación fijó el nivel mínimo en Crítico: .*\(RU\)/)
    expect(reglas[1]).toMatch(/^El detector de exposición fijó el nivel mínimo en Alto/)
    expect(reglas[2]).toMatch(/^La puerta de línea base bajó el nivel a Medio/)
    expect(reglas[3]).toBe('La detección de novedad elevó el nivel por el primer acceso a carpeta:Sueldos.')
  })
})

describe('novedad de recurso en la explicacion', () => {
  it('se reconoce y se redacta como hecho, sin direccion', () => {
    expect(esNovedad('primer acceso a proceso:7z.exe')).toBe(true)
    expect(esNovedad('n_events')).toBe(false)
    const frase = (feature: string) => featureFrase({ feature, z_score: 1, direccion: 'por_encima' })
    expect(frase('primer acceso a proceso:7z.exe')).toBe('Usó por primera vez el programa 7z.exe')
    expect(frase('primer acceso a carpeta_vigilada:Sueldos 2026 (informativo)')).toBe(
      'Usó por primera vez la carpeta vigilada Sueldos 2026',
    )
    expect(frase('primer acceso a proceso_destino:7z.exe->203.0.113.7')).toBe(
      'Usó por primera vez la conexión 7z.exe->203.0.113.7',
    )
    expect(frase('primer acceso a algo_raro')).toBe('Usó por primera vez algo_raro')
    expect(frase('primer acceso a otro:x')).toBe('Usó por primera vez otro:x')
  })

  it('minusculaInicial solo cambia la primera letra', () => {
    expect(minusculaInicial('Usó por primera vez la carpeta Sueldos')).toBe('usó por primera vez la carpeta Sueldos')
    expect(minusculaInicial('')).toBe('')
  })
})
