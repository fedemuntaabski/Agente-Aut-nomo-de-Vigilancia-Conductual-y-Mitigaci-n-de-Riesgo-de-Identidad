const STORAGE_KEY = 'ueba-dashboard-key'
const ENV_FALLBACK = import.meta.env.VITE_SCORING_API_KEY as string | undefined

/**
 * Key del tier dashboard (X-API-Key), pedida por formulario en /umbrales y guardada
 * en sessionStorage en vez de hornearse en el bundle de Vite. Sigue siendo una sola
 * key compartida, no autenticación real por usuario: el fix completo (exigir tier
 * admin en las rutas de escritura, no dashboard) requiere un cambio en
 * api/app/scoring/auth.py, fuera de este alcance.
 */
export function getDashboardKey(): string | undefined {
  return sessionStorage.getItem(STORAGE_KEY) || ENV_FALLBACK || undefined
}

export function setDashboardKey(key: string): void {
  sessionStorage.setItem(STORAGE_KEY, key)
}

export function clearDashboardKey(): void {
  sessionStorage.removeItem(STORAGE_KEY)
}

export function hasDashboardKey(): boolean {
  return Boolean(getDashboardKey())
}
