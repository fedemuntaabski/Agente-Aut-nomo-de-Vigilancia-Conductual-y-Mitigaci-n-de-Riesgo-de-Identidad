import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { getReentrenamiento, putReentrenamiento } from '../api/reentrenamiento'

export function useReentrenamiento() {
  const queryClient = useQueryClient()
  const query = useQuery({
    queryKey: ['reentrenamiento'],
    queryFn: getReentrenamiento,
    retry: (failureCount) => failureCount < 2,
  })
  const save = useMutation({
    mutationFn: ({ periodoDias, ventanaHoraria }: { periodoDias: number; ventanaHoraria: string | null }) =>
      putReentrenamiento(periodoDias, ventanaHoraria),
    onSuccess: (data) => {
      queryClient.setQueryData(['reentrenamiento'], data)
    },
  })
  return { ...query, save }
}
