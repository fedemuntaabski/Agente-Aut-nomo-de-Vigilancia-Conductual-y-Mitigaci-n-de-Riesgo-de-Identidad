// DEMO/DEV-ONLY: hook detrás del botón "Borrar usuario" de UserDetailPage.tsx.
// Sacar junto con el resto de esta feature antes de producto final (ver
// client.ts:del y api/usuarios.ts:deleteUsuario).
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { deleteUsuario } from '../api/usuarios'

export function useDeleteUsuario(uid: string) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: () => deleteUsuario(uid),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['usuarios'] })
    },
  })
}
