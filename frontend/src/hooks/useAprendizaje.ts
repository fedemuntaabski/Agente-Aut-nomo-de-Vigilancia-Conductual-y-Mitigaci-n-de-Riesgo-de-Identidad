import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { getAprendizaje, putAprendizaje } from '../api/aprendizaje'
import { recordAuditEntry } from '../lib/auditLog'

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
      const previous = queryClient.getQueryData(['aprendizaje'])
      queryClient.setQueryData(['aprendizaje'], data)
      recordAuditEntry('aprendizaje', previous, data)
    },
  })
  return { ...query, save }
}
