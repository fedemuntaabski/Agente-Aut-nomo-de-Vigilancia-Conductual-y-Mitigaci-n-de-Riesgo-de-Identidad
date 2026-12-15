import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import AdminKeyForm from '../components/AdminKeyForm'
import { useLogin } from '../hooks/useLogin'
import { ApiError } from '../api/client'
import { consumirSesionVencida, hasDashboardRole, setDashboardKey, setDashboardRole } from '../lib/dashboardAuth'

function LoginPage() {
  const navigate = useNavigate()
  const { mutate, isPending, error } = useLogin()
  const [sesionVencida] = useState(consumirSesionVencida)
  // Solo un 401 es "credenciales": un fallo de red/CORS (fetch rechazado) o un
  // 5xx no tiene nada que ver con la password y antes se mostraba igual.
  const mensajeError = !error
    ? null
    : error instanceof ApiError && error.status === 401
      ? 'Usuario o contraseña inválidos.'
      : error instanceof ApiError
        ? `La API respondió con un error (${error.status}). Probá de nuevo en unos segundos.`
        : 'No se pudo conectar con la API. Revisá que esté levantada y que VITE_API_URL y SCORING_CORS_ORIGINS coincidan con esta dirección.'

  useEffect(() => {
    if (hasDashboardRole()) {
      navigate('/', { replace: true })
    }
  }, [navigate])

  function handleSubmit(username: string, password: string) {
    mutate(
      { username, password },
      {
        onSuccess: (data) => {
          setDashboardRole(data.role)
          if (data.api_key) setDashboardKey(data.api_key)
          navigate('/', { replace: true })
        },
      },
    )
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-bg px-4">
      <AdminKeyForm
        error={mensajeError ?? (sesionVencida ? 'La sesión venció; volvé a iniciar sesión.' : null)}
        pending={isPending}
        onSubmit={handleSubmit}
      />
    </div>
  )
}

export default LoginPage
