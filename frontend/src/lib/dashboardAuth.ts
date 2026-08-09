const STORAGE_KEY = 'ueba-dashboard-key'
const ROLE_STORAGE_KEY = 'ueba-dashboard-role'
const ENV_FALLBACK = import.meta.env.VITE_SCORING_ADMIN_KEY as string | undefined

/**
 * Key admin (X-API-Key) para los 3 PUT /config/* (todos tier admin, ver
 * routes.py). El login usuario/contraseña (POST /auth/login, authenticate()
 * en auth.py) está implementado pero desconectado de ThresholdsConfigPage —
 * pospuesto a una iteración futura. Mientras tanto, VITE_SCORING_ADMIN_KEY
 * (dev-only, ver frontend/.env.example) es la vía normal de conseguir la
 * key sin pedírsela a nadie. sessionStorage sigue chequeándose primero: si
 * el login se reconecta, una key guardada por login le sigue ganando al
 * fallback de env sin tocar esta función.
 */
export function getDashboardKey(): string | undefined {
  return sessionStorage.getItem(STORAGE_KEY) || ENV_FALLBACK || undefined
}

export function setDashboardKey(key: string): void {
  sessionStorage.setItem(STORAGE_KEY, key)
}

export function clearDashboardKey(): void {
  sessionStorage.removeItem(STORAGE_KEY)
  sessionStorage.removeItem(ROLE_STORAGE_KEY)
}

export function hasDashboardKey(): boolean {
  return Boolean(getDashboardKey())
}

export function getDashboardRole(): string | undefined {
  return sessionStorage.getItem(ROLE_STORAGE_KEY) || undefined
}

export function setDashboardRole(role: string): void {
  sessionStorage.setItem(ROLE_STORAGE_KEY, role)
}

export function hasDashboardRole(): boolean {
  return Boolean(getDashboardRole())
}
