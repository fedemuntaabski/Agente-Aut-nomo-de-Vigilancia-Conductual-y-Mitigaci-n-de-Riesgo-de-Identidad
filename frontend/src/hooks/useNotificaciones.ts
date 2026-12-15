import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { getNotificaciones, putNotificaciones } from '../api/notificaciones'

export function useNotificaciones() {
  const queryClient = useQueryClient()
  const query = useQuery({
    queryKey: ['notificaciones'],
    queryFn: getNotificaciones,
    retry: (failureCount) => failureCount < 2,
  })
  const save = useMutation({
    mutationFn: putNotificaciones,
    onSuccess: (data) => {
      queryClient.setQueryData(['notificaciones'], data)
    },
  })
  return { ...query, save }
}
