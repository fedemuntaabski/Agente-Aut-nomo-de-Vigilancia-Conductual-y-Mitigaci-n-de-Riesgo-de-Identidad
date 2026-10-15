import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { getIam, probarIam, putIam } from '../api/iam'
import type { IAMProveedor } from '../types'

export function useIam() {
  const queryClient = useQueryClient()
  const query = useQuery({
    queryKey: ['iam'],
    queryFn: getIam,
    retry: (failureCount) => failureCount < 2,
  })
  const save = useMutation({
    mutationFn: (proveedores: IAMProveedor[]) => putIam(proveedores),
    onSuccess: (data) => {
      queryClient.setQueryData(['iam'], data)
    },
  })
  const probar = useMutation({ mutationFn: probarIam })
  return { ...query, save, probar }
}
