import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { getUmbrales, putUmbrales } from '../api/umbrales'

export function useUmbrales() {
  const queryClient = useQueryClient()
  const query = useQuery({ queryKey: ['umbrales'], queryFn: getUmbrales })
  const save = useMutation({
    mutationFn: putUmbrales,
    onSuccess: (data) => queryClient.setQueryData(['umbrales'], data),
  })
  return { ...query, save }
}
