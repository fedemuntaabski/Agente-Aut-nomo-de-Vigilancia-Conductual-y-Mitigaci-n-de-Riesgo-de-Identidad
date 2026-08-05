// Capa visual/de notificación para la demo en vivo. Es puramente aditiva: no
// consume endpoints nuevos ni cambia el intervalo de polling — solo observa los
// datos que ['usuarios'] ya trae al cache de React Query.
//
// Para apagar una pieza durante la demo, poner su flag en false (o comentar la
// línea y dejar `= false`). Cada consumidor corta en su primera línea, así que
// apagar un flag no deja código a medio ejecutar.

/** Toasts de sonner dentro de la página. */
export const DEMO_TOASTS_ENABLED = true
/** Notificaciones de escritorio (window.Notification). */
export const DEMO_DESKTOP_NOTIFICATIONS_ENABLED = true
/** Pulso de color en la fila que se actualizó. */
export const DEMO_ROW_PULSE_ENABLED = true
/** Panel de "actividad reciente" sobre las tablas. */
export const DEMO_ACTIVITY_PANEL_ENABLED = true

/** Delta mínimo de risk_score_hibrido para avisar sin cambio de nivel. */
export const SCORE_DELTA_MIN = 5
/** Duración del toast normal (ms). */
export const TOAST_MS = 4500
/** Duración del toast de enforcement (ms). */
export const TOAST_ENFORCEMENT_MS = 7500
/** Toasts visibles a la vez; el resto queda apilado por sonner. */
export const MAX_VISIBLE_TOASTS = 4
/** Tope de toasts por tick de polling; el excedente se resume en uno solo. */
export const MAX_TOASTS_POR_TICK = 4
/** Duración del pulso de fila (ms). Debe coincidir con la animación en index.css. */
export const PULSE_MS = 1800
/** Eventos retenidos por el panel de actividad reciente. */
export const MAX_EVENTOS_RECIENTES = 10

/**
 * accion_id que implican acción real sobre el host (no solo alertar) y que
 * merecen la variante visual fuerte.
 */
export const ACCIONES_FUERTES = ['terminar_procesos', 'terminar_y_denegar']
