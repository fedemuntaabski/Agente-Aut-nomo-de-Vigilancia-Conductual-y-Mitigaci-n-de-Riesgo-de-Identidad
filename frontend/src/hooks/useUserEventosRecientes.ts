import { useQuery } from '@tanstack/react-query'
import { getUserEventosRecientes } from '../api/eventosRecientes'
import { POLL_INTERVAL_MS } from '../lib/queryConfig'

export function useUserEventosRecientes(uid: string) {
  return useQuery({
    queryKey: ['userEventosRecientes', uid],
    queryFn: () => getUserEventosRecientes(uid),
    refetchInterval: POLL_INTERVAL_MS,
    staleTime: POLL_INTERVAL_MS,
  })
}
