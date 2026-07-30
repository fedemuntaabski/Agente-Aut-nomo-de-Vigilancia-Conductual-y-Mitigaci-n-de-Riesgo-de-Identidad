import { useQuery } from '@tanstack/react-query'
import { getUsuariosHistorial } from '../api/usuariosHistorial'
import { POLL_INTERVAL_MS } from '../lib/queryConfig'

export function useUsuariosHistorial() {
  return useQuery({
    queryKey: ['usuariosHistorial'],
    queryFn: getUsuariosHistorial,
    refetchInterval: POLL_INTERVAL_MS,
    staleTime: POLL_INTERVAL_MS,
  })
}
