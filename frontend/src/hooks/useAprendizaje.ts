import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { getAprendizaje, putAprendizaje } from '../api/aprendizaje'

export function useAprendizaje() {
  const queryClient = useQueryClient()
  const query = useQuery({
    queryKey: ['aprendizaje'],
    queryFn: getAprendizaje,
    retry: (failureCount) => failureCount < 2,
  })
  const save = useMutation({
    mutationFn: (umbralUsuarioNuevoTotalEvents: number) => putAprendizaje(umbralUsuarioNuevoTotalEvents),
    onSuccess: (data) => {
      queryClient.setQueryData(['aprendizaje'], data)
    },
  })
  return { ...query, save }
}
