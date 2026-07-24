import { useQuery } from '@tanstack/react-query'
import { getUserHistorial } from '../api/historial'
import { POLL_INTERVAL_MS } from '../lib/queryConfig'

export function useUserHistorial(uid: string) {
  return useQuery({
    queryKey: ['userHistorial', uid],
    queryFn: () => getUserHistorial(uid),
    refetchInterval: POLL_INTERVAL_MS,
    staleTime: POLL_INTERVAL_MS,
  })
}
