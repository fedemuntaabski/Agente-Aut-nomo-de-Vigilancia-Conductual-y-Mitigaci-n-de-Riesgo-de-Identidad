import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { BrowserRouter, Routes, Route, Navigate, NavLink, useNavigate } from 'react-router-dom'
import { Activity, Bell, ClipboardList, History, LogOut, SlidersHorizontal, Users } from 'lucide-react'
import { Toaster } from 'sonner'
import UsersListPage from './pages/UsersListPage'
import UserDetailPage from './pages/UserDetailPage'
import UserExplanationPage from './pages/UserExplanationPage'
import HistorialUsuariosPage from './pages/HistorialUsuariosPage'
import AlertsPage from './pages/AlertsPage'
import ThresholdsConfigPage from './pages/ThresholdsConfigPage'
import AuditoriaPage from './pages/AuditoriaPage'
import SystemHealthPage from './pages/SystemHealthPage'
import LoginPage from './pages/LoginPage'
import ThemeToggle from './components/ThemeToggle'
import DemoNotificationsProvider from './components/DemoNotificationsProvider'
import NotificationPermissionButton from './components/NotificationPermissionButton'
import { DEMO_TOASTS_ENABLED, MAX_VISIBLE_TOASTS } from './lib/demoNotifications'
import { clearDashboardKey, hasDashboardRole } from './lib/dashboardAuth'
import { logout } from './api/client'

const queryClient = new QueryClient()

const navLinkClass = ({ isActive }: { isActive: boolean }) =>
  `flex shrink-0 items-center gap-2 rounded-md px-3 py-2 text-sm font-medium transition-colors ${
    isActive
      ? 'bg-brand/15 text-brand'
      : 'text-text-secondary hover:bg-surface-hover hover:text-text'
  }`

function Navbar() {
  const navigate = useNavigate()

  function handleLogout() {
    void logout().finally(() => {
      clearDashboardKey()
      navigate('/login', { replace: true })
    })
  }

  return (
    <nav className="sticky top-0 z-10 border-b border-border bg-surface px-4 py-3 shadow-card-sm">
      <div className="mx-auto flex max-w-6xl items-center gap-2 overflow-x-auto">
        {/* Fondo claro fijo: el logo es azul marino sobre transparente y en modo
            oscuro no se leería directo sobre la navbar. */}
        <span className="mr-2 flex shrink-0 items-center rounded-md bg-white px-2 py-1">
          <img src="/logo_umbral.png" alt="UMBRAL" className="h-8 w-auto" />
        </span>
        <NavLink to="/" end className={navLinkClass}>
          <Users className="h-4 w-4" />
          Usuarios
        </NavLink>
        <NavLink to="/historial" className={navLinkClass}>
          <History className="h-4 w-4" />
          Con historial
        </NavLink>
        <NavLink to="/alertas" className={navLinkClass}>
          <Bell className="h-4 w-4" />
          Alertas
        </NavLink>
        <NavLink to="/umbrales" className={navLinkClass}>
          <SlidersHorizontal className="h-4 w-4" />
          Umbrales
        </NavLink>
        <NavLink to="/auditoria" className={navLinkClass}>
          <ClipboardList className="h-4 w-4" />
          Auditoría
        </NavLink>
        <NavLink to="/salud" className={navLinkClass}>
          <Activity className="h-4 w-4" />
          Estado del sistema
        </NavLink>
        <div className="ml-auto flex shrink-0 items-center gap-2">
          <NotificationPermissionButton />
          <ThemeToggle />
          <button
            type="button"
            onClick={handleLogout}
            className="flex shrink-0 items-center gap-2 rounded-md px-3 py-2 text-sm font-medium text-text-secondary transition-colors hover:bg-surface-hover hover:text-text"
          >
            <LogOut className="h-4 w-4" />
            Salir
          </button>
        </div>
      </div>
    </nav>
  )
}

// Gate: sin rol de sesión (seteado por LoginPage tras /auth/login), redirige a
// /login. No reemplaza la auth real del backend (X-API-Key por tier, sin tocar) —
// es solo el gate de acceso a la UI.
function ProtectedShell() {
  if (!hasDashboardRole()) {
    return <Navigate to="/login" replace />
  }
  return (
    <>
      <Navbar />
      <main className="mx-auto max-w-6xl px-4 py-8 sm:px-6">
        <Routes>
          <Route path="/" element={<UsersListPage />} />
          <Route path="/usuarios/:uid" element={<UserDetailPage />} />
          <Route path="/usuarios/:uid/explicacion" element={<UserExplanationPage />} />
          <Route path="/historial" element={<HistorialUsuariosPage />} />
          <Route path="/alertas" element={<AlertsPage />} />
          <Route path="/umbrales" element={<ThresholdsConfigPage />} />
          <Route path="/auditoria" element={<AuditoriaPage />} />
          <Route path="/salud" element={<SystemHealthPage />} />
        </Routes>
      </main>
    </>
  )
}

function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <DemoNotificationsProvider>
        <BrowserRouter>
          <Routes>
            <Route path="/login" element={<LoginPage />} />
            <Route path="/*" element={<ProtectedShell />} />
          </Routes>
        </BrowserRouter>
        {/* Toaster de la capa de demo, montado una sola vez. offset deja libre la navbar sticky. */}
        {DEMO_TOASTS_ENABLED && (
          <Toaster position="top-right" offset="72px" visibleToasts={MAX_VISIBLE_TOASTS} />
        )}
      </DemoNotificationsProvider>
    </QueryClientProvider>
  )
}

export default App
