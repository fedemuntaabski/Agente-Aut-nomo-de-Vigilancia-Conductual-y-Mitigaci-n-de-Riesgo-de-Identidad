import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { getReentrenamiento, putReentrenamiento } from '../api/reentrenamiento'

export function useReentrenamiento() {
  const queryClient = useQueryClient()
  const query = useQuery({ queryKey: ['reentrenamiento'], queryFn: getReentrenamiento })
  const save = useMutation({
    mutationFn: putReentrenamiento,
    onSuccess: (data) => queryClient.setQueryData(['reentrenamiento'], data),
  })
  return { ...query, save }
}
