import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { BrowserRouter, Routes, Route, NavLink } from 'react-router-dom'
import { Activity, Bell, ClipboardList, History, ShieldHalf, SlidersHorizontal, Users } from 'lucide-react'
import { Toaster } from 'sonner'
import UsersListPage from './pages/UsersListPage'
import UserDetailPage from './pages/UserDetailPage'
import HistorialUsuariosPage from './pages/HistorialUsuariosPage'
import AlertsPage from './pages/AlertsPage'
import ThresholdsConfigPage from './pages/ThresholdsConfigPage'
import AuditoriaPage from './pages/AuditoriaPage'
import SystemHealthPage from './pages/SystemHealthPage'
import ThemeToggle from './components/ThemeToggle'
import DemoNotificationsProvider from './components/DemoNotificationsProvider'
import NotificationPermissionButton from './components/NotificationPermissionButton'
import { DEMO_TOASTS_ENABLED, MAX_VISIBLE_TOASTS } from './lib/demoNotifications'

const queryClient = new QueryClient()

const navLinkClass = ({ isActive }: { isActive: boolean }) =>
  `flex shrink-0 items-center gap-2 rounded-md px-3 py-2 text-sm font-medium transition-colors ${
    isActive
      ? 'bg-brand/15 text-brand'
      : 'text-text-secondary hover:bg-surface-hover hover:text-text'
  }`

function Navbar() {
  return (
    <nav className="sticky top-0 z-10 border-b border-border bg-surface px-4 py-3">
      <div className="mx-auto flex max-w-6xl items-center gap-2 overflow-x-auto">
        <span className="mr-2 flex shrink-0 items-center gap-2 font-semibold text-text">
          <ShieldHalf className="h-5 w-5 text-brand" />
          UEBA Dashboard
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
        </div>
      </div>
    </nav>
  )
}

function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <DemoNotificationsProvider>
        <BrowserRouter>
          <Navbar />
          <main className="mx-auto max-w-6xl px-4 py-6 sm:px-6">
            <Routes>
              <Route path="/" element={<UsersListPage />} />
              <Route path="/usuarios/:uid" element={<UserDetailPage />} />
              <Route path="/historial" element={<HistorialUsuariosPage />} />
              <Route path="/alertas" element={<AlertsPage />} />
              <Route path="/umbrales" element={<ThresholdsConfigPage />} />
              <Route path="/auditoria" element={<AuditoriaPage />} />
              <Route path="/salud" element={<SystemHealthPage />} />
            </Routes>
          </main>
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
