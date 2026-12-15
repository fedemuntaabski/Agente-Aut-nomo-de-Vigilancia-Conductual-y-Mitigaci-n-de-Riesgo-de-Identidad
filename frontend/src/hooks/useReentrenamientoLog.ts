import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { getReentrenamientoLog, postReentrenamientoLog } from '../api/reentrenamientoLog'

export function useReentrenamientoLog() {
  const queryClient = useQueryClient()
  const query = useQuery({
    queryKey: ['reentrenamiento-log'],
    queryFn: getReentrenamientoLog,
    retry: (failureCount) => failureCount < 2,
  })
  const create = useMutation({
    mutationFn: postReentrenamientoLog,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['reentrenamiento-log'] }),
  })
  return { ...query, create }
}
