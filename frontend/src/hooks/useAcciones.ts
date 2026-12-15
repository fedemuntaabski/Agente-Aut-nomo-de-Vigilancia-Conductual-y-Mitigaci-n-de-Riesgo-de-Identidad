import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { getAcciones, putAcciones } from '../api/acciones'

export function useAcciones() {
  const queryClient = useQueryClient()
  const query = useQuery({
    queryKey: ['acciones'],
    queryFn: getAcciones,
    retry: (failureCount) => failureCount < 2,
  })
  const save = useMutation({
    mutationFn: putAcciones,
    onSuccess: (data) => {
      queryClient.setQueryData(['acciones'], data)
    },
  })
  return { ...query, save }
}
