import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { BrowserRouter, Routes, Route, NavLink } from 'react-router-dom'
import UsersListPage from './pages/UsersListPage'
import UserDetailPage from './pages/UserDetailPage'
import ThresholdsConfigPage from './pages/ThresholdsConfigPage'
import SystemHealthPage from './pages/SystemHealthPage'

const queryClient = new QueryClient()

const navLinkClass = ({ isActive }: { isActive: boolean }) =>
  `px-3 py-2 rounded-md text-sm font-medium ${
    isActive ? 'bg-slate-900 text-white' : 'text-slate-600 hover:bg-slate-100'
  }`

function Navbar() {
  return (
    <nav className="border-b border-slate-200 bg-white px-4 py-3">
      <div className="mx-auto flex max-w-5xl items-center gap-2">
        <span className="mr-4 font-semibold text-slate-900">UEBA Dashboard</span>
        <NavLink to="/" end className={navLinkClass}>
          Usuarios
        </NavLink>
        <NavLink to="/umbrales" className={navLinkClass}>
          Umbrales
        </NavLink>
        <NavLink to="/salud" className={navLinkClass}>
          Estado del sistema
        </NavLink>
      </div>
    </nav>
  )
}

function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <Navbar />
        <main className="mx-auto max-w-5xl px-4 py-6">
          <Routes>
            <Route path="/" element={<UsersListPage />} />
            <Route path="/usuarios/:uid" element={<UserDetailPage />} />
            <Route path="/umbrales" element={<ThresholdsConfigPage />} />
            <Route path="/salud" element={<SystemHealthPage />} />
          </Routes>
        </main>
      </BrowserRouter>
    </QueryClientProvider>
  )
}

export default App
