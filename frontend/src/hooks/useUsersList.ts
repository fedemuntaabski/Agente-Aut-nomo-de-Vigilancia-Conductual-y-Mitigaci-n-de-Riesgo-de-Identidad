import { useQuery } from '@tanstack/react-query'
import { getUsuarios } from '../api/usuarios'
import { POLL_INTERVAL_MS } from '../lib/queryConfig'

export function useUsersList(params: { limit: number; offset: number }) {
  return useQuery({
    queryKey: ['usuarios', params],
    queryFn: () => getUsuarios(params),
    refetchInterval: POLL_INTERVAL_MS,
    staleTime: POLL_INTERVAL_MS,
  })
}
