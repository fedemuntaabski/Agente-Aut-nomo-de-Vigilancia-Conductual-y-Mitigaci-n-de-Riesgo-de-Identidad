const STORAGE_KEY = 'ueba-dashboard-key'
const ROLE_STORAGE_KEY = 'ueba-dashboard-role'

/**
 * Token de sesión (X-API-Key) que devuelve POST /auth/login: opaco, vence a
 * las 8 h y se invalida con POST /auth/logout (auth.py, crear_sesion). Nunca
 * es la key fija de admin/operador; esa no sale del servidor ni del bundle.
 */
export function getDashboardKey(): string | undefined {
  return sessionStorage.getItem(STORAGE_KEY) || undefined
}

export function setDashboardKey(key: string): void {
  sessionStorage.setItem(STORAGE_KEY, key)
}

export function clearDashboardKey(): void {
  sessionStorage.removeItem(STORAGE_KEY)
  sessionStorage.removeItem(ROLE_STORAGE_KEY)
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
