import { useEffect } from 'react'
import { useNavigate } from 'react-router-dom'
import AdminKeyForm from '../components/AdminKeyForm'
import { useLogin } from '../hooks/useLogin'
import { hasDashboardRole, setDashboardKey, setDashboardRole } from '../lib/dashboardAuth'

function LoginPage() {
  const navigate = useNavigate()
  const { mutate, isPending, isError } = useLogin()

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
    <div className="flex min-h-screen items-center justify-center bg-surface px-4">
      <AdminKeyForm invalid={isError} pending={isPending} onSubmit={handleSubmit} />
    </div>
  )
}

export default LoginPage
