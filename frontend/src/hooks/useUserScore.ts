import { useQuery } from '@tanstack/react-query'
import { getUserScore } from '../api/scoring'
import { ApiError } from '../api/client'
import { POLL_INTERVAL_MS } from '../lib/queryConfig'

export function useUserScore(uid: string) {
  return useQuery({
    queryKey: ['userScore', uid],
    queryFn: () => getUserScore(uid),
    refetchInterval: POLL_INTERVAL_MS,
    staleTime: POLL_INTERVAL_MS,
    retry: (failureCount, error) => {
      if (error instanceof ApiError && error.status === 404) return false
      return failureCount < 2
    },
  })
}
