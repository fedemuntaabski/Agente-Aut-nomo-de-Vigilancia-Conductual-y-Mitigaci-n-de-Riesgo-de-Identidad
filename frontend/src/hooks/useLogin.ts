import { useMutation } from '@tanstack/react-query'
import { login } from '../api/auth'

export function useLogin() {
  return useMutation({
    mutationFn: ({ username, password }: { username: string; password: string }) =>
      login(username, password),
  })
}
