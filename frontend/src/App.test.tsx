import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { render, screen } from '@testing-library/react'
import App from './App'

beforeEach(() => {
  // Las paginas piden datos al montar: fetch que nunca resuelve, sin red.
  vi.stubGlobal('fetch', vi.fn().mockReturnValue(new Promise(() => {})))
})

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('guardia de sesion', () => {
  it('sin sesion, una ruta protegida redirige al login', () => {
    window.history.pushState({}, '', '/umbrales')
    render(<App />)
    expect(window.location.pathname).toBe('/login')
    expect(screen.queryByRole('navigation')).toBeNull()
  })

  it('con rol de sesion, muestra la navegacion', () => {
    sessionStorage.setItem('ueba-dashboard-role', 'admin')
    window.history.pushState({}, '', '/umbrales')
    render(<App />)
    expect(window.location.pathname).toBe('/umbrales')
    expect(screen.getByRole('navigation')).toBeInTheDocument()
  })
})
