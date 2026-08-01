import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { getUmbrales, putUmbrales } from '../api/umbrales'
import { recordAuditEntry } from '../lib/auditLog'

export function useUmbrales() {
  const queryClient = useQueryClient()
  const query = useQuery({ queryKey: ['umbrales'], queryFn: getUmbrales })
  const save = useMutation({
    mutationFn: putUmbrales,
    onSuccess: (data) => {
      const previous = queryClient.getQueryData(['umbrales'])
      queryClient.setQueryData(['umbrales'], data)
      recordAuditEntry('umbrales', previous, data)
    },
  })
  return { ...query, save }
}
