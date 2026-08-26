import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { getNotificaciones, putNotificaciones } from '../api/notificaciones'
import { recordAuditEntry } from '../lib/auditLog'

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
      const previous = queryClient.getQueryData(['notificaciones'])
      queryClient.setQueryData(['notificaciones'], data)
      recordAuditEntry('notificaciones', previous, data)
    },
  })
  return { ...query, save }
}
