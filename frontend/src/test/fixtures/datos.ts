import umbrales from './umbrales.json'
import type { UsuariosListOut, UsuarioResumen } from '../../types'

export const UMBRALES = umbrales as Record<string, [number, number]>

function usuario(parcial: Partial<UsuarioResumen> & Pick<UsuarioResumen, 'uid'>): UsuarioResumen {
  return {
    risk_score_hibrido: 20,
    nivel_sugerido: 'bajo',
    cobertura: 'completa',
    accion_sugerida: 'Sin accion.',
    ultima_actividad: '2017-12-11T09:24:14+00:00',
    en_aprendizaje: false,
    total_events: 38,
    umbral_aprendizaje: 20,
    segundos_sin_eventos: 0,
    sin_reportar: false,
    cola_clases: [],
    en_cola: false,
    ...parcial,
  }
}

/** Listado con un usuario por situacion: critico en cola y sin reportar, alto,
 * alto con score en otra franja, bajo en aprendizaje y uno sin score. */
export const USUARIOS: UsuariosListOut = {
  items: [
    usuario({ uid: 'dani-bajo', risk_score_hibrido: 12.3, en_aprendizaje: true, total_events: 5 }),
    usuario({
      uid: 'ana-critico',
      risk_score_hibrido: 95.24,
      nivel_sugerido: 'critico',
      accion_sugerida: 'terminar_y_denegar',
      segundos_sin_eventos: 900,
      sin_reportar: true,
      cola_clases: ['exfiltracion', 'privilegios'],
      en_cola: true,
    }),
    usuario({ uid: 'beto-alto', risk_score_hibrido: 75, nivel_sugerido: 'alto', cobertura: 'parcial', accion_sugerida: 'denegar_carpeta' }),
    usuario({ uid: 'carla-piso', risk_score_hibrido: 50, nivel_sugerido: 'alto', accion_sugerida: 'denegar_carpeta' }),
    usuario({
      uid: 'eva-nueva',
      risk_score_hibrido: null,
      nivel_sugerido: null,
      cobertura: 'sin_score',
      accion_sugerida: null,
      ultima_actividad: null,
    }),
  ],
  total: 5,
  limit: 100,
  offset: 0,
}

export { usuario }
