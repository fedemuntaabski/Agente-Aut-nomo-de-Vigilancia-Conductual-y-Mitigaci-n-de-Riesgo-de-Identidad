import { post } from './client'
import { LoginOutSchema } from '../types/schemas'
import type { LoginOut } from '../types'

export function login(username: string, password: string): Promise<LoginOut> {
  return post('/auth/login', LoginOutSchema, { username, password })
}
