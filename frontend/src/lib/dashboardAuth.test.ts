import { beforeEach, describe, expect, it, vi } from 'vitest'
import {
  clearDashboardKey,
  getDashboardKey,
  getDashboardRole,
  hasDashboardRole,
  setDashboardKey,
  setDashboardRole,
} from './dashboardAuth'

beforeEach(() => sessionStorage.clear())

describe('dashboardAuth', () => {
  it('sin credencial: key y rol undefined', () => {
    // Tambien confirma que vitest.config.ts aisla frontend/.env (VITE_SCORING_ADMIN_KEY).
    expect(getDashboardKey()).toBeUndefined()
    expect(getDashboardRole()).toBeUndefined()
    expect(hasDashboardRole()).toBe(false)
  })

  it('guarda y lee key y rol en sessionStorage', () => {
    setDashboardKey('k-123')
    setDashboardRole('admin')
    expect(sessionStorage.getItem('ueba-dashboard-key')).toBe('k-123')
    expect(sessionStorage.getItem('ueba-dashboard-role')).toBe('admin')
    expect(getDashboardKey()).toBe('k-123')
    expect(getDashboardRole()).toBe('admin')
    expect(hasDashboardRole()).toBe(true)
  })

  it('logout borra key y rol', () => {
    setDashboardKey('k-123')
    setDashboardRole('operador')
    clearDashboardKey()
    expect(sessionStorage.length).toBe(0)
    expect(getDashboardKey()).toBeUndefined()
    expect(hasDashboardRole()).toBe(false)
  })

  it('valor vacio cuenta como sin credencial', () => {
    sessionStorage.setItem('ueba-dashboard-key', '')
    sessionStorage.setItem('ueba-dashboard-role', '')
    expect(getDashboardKey()).toBeUndefined()
    expect(hasDashboardRole()).toBe(false)
  })

  it('fallback a VITE_SCORING_ADMIN_KEY, y la key del login le gana', async () => {
    vi.stubEnv('VITE_SCORING_ADMIN_KEY', 'env-key')
    vi.resetModules()
    const mod = await import('./dashboardAuth')
    expect(mod.getDashboardKey()).toBe('env-key')
    mod.setDashboardKey('login-key')
    expect(mod.getDashboardKey()).toBe('login-key')
  })
})
