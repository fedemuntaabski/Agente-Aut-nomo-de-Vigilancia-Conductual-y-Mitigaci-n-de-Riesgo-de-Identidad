import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { getReentrenamiento, putReentrenamiento } from '../api/reentrenamiento'
import { recordAuditEntry } from '../lib/auditLog'

export function useReentrenamiento() {
  const queryClient = useQueryClient()
  const query = useQuery({ queryKey: ['reentrenamiento'], queryFn: getReentrenamiento })
  const save = useMutation({
    mutationFn: ({ periodoDias, ventanaHoraria }: { periodoDias: number; ventanaHoraria: string | null }) =>
      putReentrenamiento(periodoDias, ventanaHoraria),
    onSuccess: (data) => {
      const previous = queryClient.getQueryData(['reentrenamiento'])
      queryClient.setQueryData(['reentrenamiento'], data)
      recordAuditEntry('reentrenamiento', previous, data)
    },
  })
  return { ...query, save }
}
