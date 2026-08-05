import { useState } from 'react'
import { Bell, BellOff, BellRing } from 'lucide-react'
import { DEMO_DESKTOP_NOTIFICATIONS_ENABLED } from '../lib/demoNotifications'
import { pedirPermiso, permisoActual } from '../lib/desktopNotify'
import type { EstadoPermiso } from '../lib/desktopNotify'

/**
 * Pide el permiso de notificaciones de escritorio, siempre desde un click
 * explícito — nunca automáticamente al cargar la página.
 *
 * El estado que muestra sale de `Notification.permission`, que es la fuente de
 * verdad del navegador: si el usuario lo revoca desde la barra de direcciones,
 * el botón lo refleja en el próximo render.
 */
function NotificationPermissionButton() {
  const [estado, setEstado] = useState<EstadoPermiso>(() => permisoActual())
  const [pidiendo, setPidiendo] = useState(false)

  if (!DEMO_DESKTOP_NOTIFICATIONS_ENABLED) return null

  const onClick = async () => {
    if (estado !== 'default' || pidiendo) return
    setPidiendo(true)
    try {
      setEstado(await pedirPermiso())
    } finally {
      setPidiendo(false)
    }
  }

  const config: Record<EstadoPermiso, { Icono: typeof Bell; clase: string; texto: string }> = {
    default: {
      Icono: Bell,
      clase: 'border-border text-text-secondary hover:border-border-strong hover:bg-surface-hover hover:text-text',
      texto: 'Activar notificaciones de escritorio para la demo',
    },
    granted: {
      Icono: BellRing,
      clase: 'border-risk-low-border bg-risk-low-bg text-risk-low-text',
      texto: 'Notificaciones de escritorio activas',
    },
    denied: {
      Icono: BellOff,
      clase: 'border-border text-text-muted opacity-70',
      texto: 'Notificaciones bloqueadas: habilitalas desde el candado de la barra de direcciones',
    },
    unsupported: {
      Icono: BellOff,
      clase: 'border-border text-text-muted opacity-70',
      texto: 'Este navegador no soporta notificaciones de escritorio',
    },
  }

  const { Icono, clase, texto } = config[estado]

  return (
    <button
      type="button"
      onClick={onClick}
      disabled={estado !== 'default' || pidiendo}
      aria-label={texto}
      title={texto}
      className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-md border transition-colors disabled:cursor-default ${clase}`}
    >
      <Icono className="h-4 w-4" />
    </button>
  )
}

export default NotificationPermissionButton
