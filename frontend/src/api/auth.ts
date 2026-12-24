import { request } from '@/api/client'
import type { LoginPayload, TokenResponse } from '@/types/auth'
import type { User } from '@/types/user'

export function login(payload: LoginPayload): Promise<TokenResponse> {
  return request<TokenResponse>({ url: '/auth/login', method: 'post', data: payload })
}

export function getCurrentUser(): Promise<User> {
  return request<User>({ url: '/auth/me', method: 'get' })
}
