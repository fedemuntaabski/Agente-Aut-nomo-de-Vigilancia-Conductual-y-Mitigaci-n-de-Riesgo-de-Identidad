const STORAGE_KEY = 'ueba-dashboard-key'
const ROLE_STORAGE_KEY = 'ueba-dashboard-role'
const ENV_FALLBACK = import.meta.env.VITE_SCORING_ADMIN_KEY as string | undefined

/**
 * Key admin (X-API-Key) para los 4 PUT /config/* (todos tier admin, ver
 * routes.py). El login usuario/contraseña (POST /auth/login, authenticate()
 * en auth.py) está conectado (App.tsx: ruta /login + gate ProtectedShell,
 * LoginPage llama setDashboardKey/setDashboardRole tras un login exitoso) —
 * una key guardada por login le gana al fallback de env sin tocar esta
 * función. VITE_SCORING_ADMIN_KEY (dev-only, ver frontend/.env.example)
 * sigue siendo el fallback para no depender del login en desarrollo.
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
