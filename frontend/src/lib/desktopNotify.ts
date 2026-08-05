// Wrapper sobre la Notification API nativa del navegador. Sin dependencias.
//
// Contrato: nada acá puede tirar. Si falta el flag, el navegador no soporta
// Notification, el permiso no está concedido o el constructor falla, se degrada
// en silencio y el toast de sonner queda como único aviso.

import { DEMO_DESKTOP_NOTIFICATIONS_ENABLED } from './demoNotifications'

export type EstadoPermiso = 'default' | 'granted' | 'denied' | 'unsupported'

export function soportaNotificaciones(): boolean {
  return typeof window !== 'undefined' && 'Notification' in window
}

export function permisoActual(): EstadoPermiso {
  if (!soportaNotificaciones()) return 'unsupported'
  try {
    return Notification.permission as EstadoPermiso
  } catch {
    return 'unsupported'
  }
}

/**
 * Pide el permiso. Solo debe llamarse desde un gesto explícito del usuario
 * (click); nunca automáticamente al cargar la página.
 */
export async function pedirPermiso(): Promise<EstadoPermiso> {
  if (!soportaNotificaciones()) return 'unsupported'
  try {
    const resultado = await Notification.requestPermission()
    return resultado as EstadoPermiso
  } catch {
    return permisoActual()
  }
}

/**
 * Muestra una notificación de escritorio. No-op si falta soporte, flag o permiso.
 *
 * @param tag        agrupa notificaciones del mismo uid: una ráfaga reemplaza el
 *                   banner anterior en vez de apilar cinco.
 * @param fuerte     true para enforcement: pide requireInteraction (los navegadores
 *                   que no lo soportan ignoran la propiedad, no rompen).
 */
export function notificar(
  titulo: string,
  cuerpo: string,
  opciones?: { tag?: string; fuerte?: boolean },
): void {
  if (!DEMO_DESKTOP_NOTIFICATIONS_ENABLED) return
  if (!soportaNotificaciones()) return
  if (permisoActual() !== 'granted') return

  try {
    new Notification(titulo, {
      body: cuerpo,
      tag: opciones?.tag,
      requireInteraction: opciones?.fuerte === true,
      icon: '/favicon.svg',
    })
  } catch {
    // Degrada en silencio: el dashboard no debe romperse por una notificación.
  }
}
