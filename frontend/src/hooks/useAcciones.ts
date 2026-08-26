import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { getAcciones, putAcciones } from '../api/acciones'
import { recordAuditEntry } from '../lib/auditLog'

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
      const previous = queryClient.getQueryData(['acciones'])
      queryClient.setQueryData(['acciones'], data)
      recordAuditEntry('acciones', previous, data)
    },
  })
  return { ...query, save }
}
